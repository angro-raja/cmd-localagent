"""Multi-language AST Repo Map using tree-sitter (with Python ast fallback) and JSON cache."""

from __future__ import annotations

import ast
import json
import os
from typing import Any

from .config import SKIP_DIRS, SKIP_EXTENSIONS
from .memory import now_iso

try:
    from tree_sitter_language_pack import get_parser as _ts_get_parser  # type: ignore[attr-defined]
    _ts_get_language = None
    _TSParser = None
    TREE_SITTER_AVAILABLE = True
except Exception:
    try:
        from tree_sitter import Parser as _TSParser
        from tree_sitter_language_pack import get_language as _ts_get_language
        _ts_get_parser = None
        TREE_SITTER_AVAILABLE = True
    except Exception:
        _ts_get_parser = None
        _ts_get_language = None
        _TSParser = None
        TREE_SITTER_AVAILABLE = False

EXT_TO_TS_LANG: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cs": "c_sharp",
    ".rb": "ruby",
    ".php": "php",
}

SYMBOL_NODE_TYPES = {
    "class_definition",
    "class_declaration",
    "struct_item",
    "struct_specifier",
    "enum_item",
    "enum_declaration",
    "interface_declaration",
    "trait_item",
    "impl_item",
    "function_definition",
    "function_declaration",
    "function_item",
    "method_definition",
    "method_declaration",
    "arrow_function",
    "export_statement",
}

_PARSER_CACHE: dict[str, Any] = {}


def _get_ts_parser(lang: str) -> Any | None:
    if not TREE_SITTER_AVAILABLE:
        return None
    if lang in _PARSER_CACHE:
        return _PARSER_CACHE[lang]
    try:
        if _ts_get_parser is not None:
            parser = _ts_get_parser(lang)
        elif _ts_get_language is not None and _TSParser is not None:
            language = _ts_get_language(lang)
            parser = _TSParser(language)
        else:
            parser = None
        _PARSER_CACHE[lang] = parser
        return parser
    except Exception:
        _PARSER_CACHE[lang] = None
        return None


def _extract_python_ast_symbols(path: str) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            tree = ast.parse(f.read(), filename=path)
    except Exception:
        return []
    syms: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            syms.append(f"class {node.name}({', '.join(methods[:5])})" if methods else f"class {node.name}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args[:4]]
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            syms.append(f"{prefix} {node.name}({', '.join(args)})")
    return syms[:20]


def _extract_ts_name(node: Any) -> str:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return name_node.text.decode("utf-8", errors="ignore").strip()
    for ch in node.children:
        if ch.type in ("identifier", "type_identifier", "property_identifier"):
            return ch.text.decode("utf-8", errors="ignore").strip()
    return ""


def _extract_tree_sitter_symbols(path: str, lang: str) -> list[str]:
    parser = _get_ts_parser(lang)
    if parser is None:
        return []
    try:
        with open(path, "rb") as f:
            source = f.read()
        if len(source) > 350_000:
            return []
        tree = parser.parse(source)
    except Exception:
        return []

    syms: list[str] = []
    seen: set[str] = set()

    def walk(node: Any, depth: int = 0) -> None:
        if len(syms) >= 22 or depth > 3:
            return
        if node.type in SYMBOL_NODE_TYPES:
            label = _extract_ts_name(node)
            if label:
                short_type = (
                    "class" if "class" in node.type
                    else "struct" if "struct" in node.type
                    else "interface" if "interface" in node.type
                    else "trait" if "trait" in node.type
                    else "enum" if "enum" in node.type
                    else "impl" if "impl" in node.type
                    else "fn"
                )
                entry = f"{short_type} {label}"
                if entry not in seen:
                    seen.add(entry)
                    syms.append(entry)
        for ch in node.children:
            walk(ch, depth + 1)

    walk(tree.root_node, 0)
    return syms


def extract_symbols(path: str) -> list[str]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".py":
        syms = _extract_python_ast_symbols(path)
        if syms:
            return syms
    lang = EXT_TO_TS_LANG.get(ext)
    if lang:
        return _extract_tree_sitter_symbols(path, lang)
    return []


def build_repo_map_data(workspace: str, max_files: int = 150, force: bool = False) -> list[dict[str, Any]]:
    cache_dir = os.path.join(workspace, ".memory")
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, "repomap.json")

    current_files: dict[str, tuple[int, int]] = {}
    for root, dirs, files in os.walk(workspace):
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
        for fn in sorted(files):
            if os.path.splitext(fn)[1].lower() in SKIP_EXTENSIONS:
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, workspace).replace("\\", "/")
            try:
                st = os.stat(full)
                current_files[rel] = (st.st_size, int(st.st_mtime))
            except OSError:
                continue
            if len(current_files) >= max_files:
                break
        if len(current_files) >= max_files:
            break

    cache: dict[str, Any] = {}
    if not force and os.path.isfile(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                cache = json.load(f)
        except Exception:
            cache = {}

    cached_entries = cache.get("entries") if isinstance(cache.get("entries"), dict) else {}
    new_entries: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []

    for rel in sorted(current_files.keys()):
        size, mtime = current_files[rel]
        full = os.path.join(workspace, rel.replace("/", os.sep))
        prev = cached_entries.get(rel)
        if isinstance(prev, dict) and prev.get("size") == size and prev.get("mtime") == mtime:
            syms = list(prev.get("symbols") or [])
        else:
            syms = extract_symbols(full)
        new_entries[rel] = {"size": size, "mtime": mtime, "symbols": syms}
        rows.append({"path": rel, "size": size, "symbols": syms})

    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump({"updated_at": now_iso(), "entries": new_entries}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return rows


def build_repo_map_text(workspace: str, max_files: int = 120, force: bool = False) -> str:
    rows = build_repo_map_data(workspace, max_files=max_files, force=force)
    engine = "tree-sitter + ast" if TREE_SITTER_AVAILABLE else "ast"
    lines = [f"REPO MAP ({workspace}, {len(rows)} files, engine={engine}):"]
    for row in rows:
        syms = row.get("symbols") or []
        if syms:
            lines.append(f"- {row['path']}: {', '.join(syms[:8])}")
        else:
            lines.append(f"- {row['path']}")
    return "\n".join(lines)
