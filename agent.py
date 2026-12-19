import ast
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any, Callable, Optional
from ollama import chat

try:
    import litellm
    LITELLM_AVAILABLE = True
except ImportError:
    litellm = None
    LITELLM_AVAILABLE = False

try:
    import tkinter as tk
    from tkinter import filedialog
except ImportError:
    tk = None
    filedialog = None

VERSION_LABEL = "V2.0"
APP_NAME = "LOCAL AGENT"
VERSION = f"{APP_NAME} {VERSION_LABEL}"

PRIMARY_MODEL = os.getenv("LOCAL_AGENT_PRIMARY_MODEL", "qwen3.5:9b")
CODER_MODEL = os.getenv("LOCAL_AGENT_CODER_MODEL", "qwen2.5-coder:14b")
FALLBACK_MODEL = os.getenv("LOCAL_AGENT_FALLBACK_MODEL", "dolphin-llama3:8b")
HEAVY_MODEL = os.getenv("LOCAL_AGENT_HEAVY_MODEL", "gemini-4-hydrogen")

CLOUD_PREFIXES = (
    "openai/", "anthropic/", "gemini/", "openrouter/",
    "groq/", "mistral/", "deepseek/", "xai/", "azure/", "bedrock/",
)

AUTO_ROUTE = True
AUTO_COMMIT = os.getenv("LOCAL_AGENT_AUTOCOMMIT", "1").strip().lower() in ("1", "true", "yes", "on")

AGENT_DIR = os.path.abspath(os.path.join(os.path.expanduser("~"), "local-agent"))
TMP_DIR = os.path.join(AGENT_DIR, ".tmp")
MEMORY_DIR = os.path.join(AGENT_DIR, ".memory")
MEMORY_FILE = os.path.join(MEMORY_DIR, "memory.json")
REPOMAP_CACHE = os.path.join(MEMORY_DIR, "repomap.json")

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SW_HIDE = getattr(subprocess, "SW_HIDE", 0)
STARTF_USESHOWWINDOW = getattr(subprocess, "STARTF_USESHOWWINDOW", 0)

SEARCH_REPLACE_RE = re.compile(
    r"(?:```[^\n]*\n)?(?P<path>[^\n`]+)\n<<<<<<< SEARCH\n(?P<search>.*?)\n=======\n(?P<replace>.*?)\n>>>>>>> REPLACE(?:\n```)?",
    re.DOTALL,
)

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"

RED = "\033[38;2;239;68;68m"
CRIMSON = "\033[38;2;185;28;28m"
ROSE = "\033[38;2;251;113;133m"
GREEN = "\033[38;2;52;211;153m"
YELLOW = "\033[38;2;251;191;36m"
CYAN = "\033[38;2;34;211;238m"
MAGENTA = "\033[38;2;244;63;94m"
SLATE = "\033[38;2;148;163;184m"
BORDER_FG = "\033[38;2;153;27;27m"
BORDER_SOFT = "\033[38;2;82;24;28m"
CARD_ACCENT = "\033[38;2;220;38;38m"
WHITE = "\033[38;2;248;250;252m"
CODE_FG = "\033[38;2;254;202;202m"
CODE_BG = "\033[48;2;36;12;16m"
PANEL_BG = "\033[48;2;22;9;12m"
PILL_DARK = "\033[48;2;52;14;18m"

NUM_CTX = 8192
NUM_PREDICT = 2048
OLLAMA_KEEP_ALIVE = "10m"
OLLAMA_CALL_TIMEOUT_SEC = 180.0
MAX_AGENT_STEPS = 16
DEFAULT_CMD_TIMEOUT_SEC = 30
STALL_WARN_SEC = 35.0
MAX_FILE_READ_CHARS = 32000
MAX_COMMAND_OUTPUT_CHARS = 3200
MAX_SEARCH_FILE_BYTES = 300_000
MAX_SEARCH_MATCHES = 40
MAX_CONTEXT_MESSAGES = 16
MAX_LESSONS = 80

SKIP_EXTENSIONS = {
    ".whtt", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".bmp",
    ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3", ".wav", ".avi",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".exe", ".dll", ".bin",
    ".db", ".sqlite", ".sqlite3", ".log", ".lock", ".pyc", ".class",
}
SKIP_DIRS = {".git", ".svn", "__pycache__", ".tmp", ".memory", "node_modules", ".venv", "venv"}

REFUSAL_PATTERNS = (
    r"\bi\s*(?:cannot|can't|won't|will not|am unable to|cannot fulfill|cannot assist)\b",
    r"\bi['’]?m\s*(?:sorry|unable|not able)\b",
    r"\bas an ai\b",
)
BLOCKED_SUBSTRINGS = (
    "shutdown", "restart-computer", "stop-computer", "wsl --shutdown",
    "bcdedit", "diskpart", "reg delete", "docker system prune", "docker volume prune",
)
HARD_BLOCKED_COMMANDS = ("format ", "del /s /q c:\\", "rd /s /q c:\\", "rmdir /s /q c:\\")
CODING_KEYWORDS = (
    "code", "script", "python", "javascript", "typescript", "powershell",
    "bash", "batch", "function", "class ", "bug", "fix", "debug", "error",
    "traceback", "exception", "compile", "syntax", "refactor", "patch",
    "api", "sql", "html", "css", "json", "yaml", "docker", "regex", "git",
    ".py", ".js", ".ts", ".ps1", ".bat", ".sh", ".cpp", ".cs", ".go", ".rs",
    "kood", "skript", "paranda", "viga", "funktsioon", "kirjuta", "loo",
)

ACTIVE_STEP_TAG = ""
TASK_PLAN: list[dict[str, str]] = []
EDITABLE_FILES: set[str] = set()
READONLY_FILES: set[str] = set()
LAST_EDITED_FILES: list[str] = []


def is_cloud_model(model_name: str) -> bool:
    low = (model_name or "").strip().lower()
    return any(low.startswith(p) for p in CLOUD_PREFIXES)


def now_clock() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def now_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _hidden_startupinfo() -> Any:
    if os.name != "nt":
        return None
    si = subprocess.STARTUPINFO()
    if STARTF_USESHOWWINDOW:
        si.dwFlags |= STARTF_USESHOWWINDOW
    si.wShowWindow = SW_HIDE
    return si


def _run_hidden_shell_command(cmd_str: str, cwd: str, timeout: int) -> subprocess.CompletedProcess[str]:
    if os.name == "nt":
        return subprocess.run(
            ["cmd.exe", "/d", "/s", "/c", cmd_str],
            shell=False, cwd=cwd, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=NO_WINDOW, startupinfo=_hidden_startupinfo(),
        )
    return subprocess.run(cmd_str, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def ensure_workspace() -> str:
    os.makedirs(AGENT_DIR, exist_ok=True)
    os.makedirs(TMP_DIR, exist_ok=True)
    os.makedirs(MEMORY_DIR, exist_ok=True)
    try:
        if os.path.abspath(os.getcwd()) != AGENT_DIR:
            os.chdir(AGENT_DIR)
    except Exception:
        pass
    return AGENT_DIR


def _extract_python_symbols(path: str) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            tree = ast.parse(f.read(), filename=path)
    except Exception:
        return []
    syms: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            syms.append(f"class {node.name}({', '.join(methods[:6])})" if methods else f"class {node.name}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args[:5]]
            syms.append(f"def {node.name}({', '.join(args)})")
    return syms[:18]


def build_repo_map(max_files: int = 120, force: bool = False) -> str:
    ensure_workspace()
    current_files: dict[str, tuple[int, int]] = {}
    for root, dirs, files in os.walk(AGENT_DIR):
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
        for fn in sorted(files):
            if os.path.splitext(fn)[1].lower() in SKIP_EXTENSIONS:
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, AGENT_DIR).replace("\\", "/")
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
    if not force and os.path.isfile(REPOMAP_CACHE):
        try:
            with open(REPOMAP_CACHE, "r", encoding="utf-8") as f:
                cache = json.load(f)
        except Exception:
            cache = {}

    cached_entries = cache.get("entries") if isinstance(cache.get("entries"), dict) else {}
    new_entries: dict[str, Any] = {}
    lines: list[str] = []
    for rel in sorted(current_files.keys()):
        size, mtime = current_files[rel]
        full = os.path.join(AGENT_DIR, rel.replace("/", os.sep))
        prev = cached_entries.get(rel)
        if isinstance(prev, dict) and prev.get("size") == size and prev.get("mtime") == mtime:
            syms = list(prev.get("symbols") or [])
        else:
            syms = _extract_python_symbols(full) if rel.endswith(".py") else []
        new_entries[rel] = {"size": size, "mtime": mtime, "symbols": syms}
        lines.append(f"- {rel}: " + ", ".join(syms[:8]) if syms else f"- {rel}")

    try:
        with open(REPOMAP_CACHE, "w", encoding="utf-8") as f:
            json.dump({"updated_at": now_iso(), "entries": new_entries}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return f"REPO MAP ({AGENT_DIR}, {len(lines)} files):\n" + "\n".join(lines[:max_files])


def load_memory() -> dict[str, list[Any]]:
    ensure_workspace()
    default_mem: dict[str, list[Any]] = {"lessons": [], "notes": []}
    if not os.path.isfile(MEMORY_FILE):
        return default_mem
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return default_mem
        return {
            "lessons": (data.get("lessons") if isinstance(data.get("lessons"), list) else [])[-MAX_LESSONS:],
            "notes": (data.get("notes") if isinstance(data.get("notes"), list) else [])[-30:],
        }
    except Exception:
        return default_mem


def save_memory(mem: dict[str, list[Any]]) -> None:
    ensure_workspace()
    payload = {
        "lessons": (mem.get("lessons") or [])[-MAX_LESSONS:],
        "notes": (mem.get("notes") or [])[-30:],
    }
    tmp_path = MEMORY_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, MEMORY_FILE)


def record_lesson(kind: str, summary: str) -> None:
    cleaned = " ".join((summary or "").strip().split())
    if not cleaned:
        return
    mem = load_memory()
    key = re.sub(r"\d+", "#", cleaned.lower())[:140]
    for item in mem["lessons"]:
        if isinstance(item, dict) and item.get("key") == key:
            item["count"] = int(item.get("count") or 1) + 1
            item["updated_at"] = now_iso()
            save_memory(mem)
            return
    mem["lessons"].append({"key": key, "kind": kind, "summary": cleaned[:260], "count": 1, "updated_at": now_iso()})
    save_memory(mem)


def consolidate_memory() -> tuple[int, int]:
    mem = load_memory()
    raw = [x for x in (mem.get("lessons") or []) if isinstance(x, dict)]
    before_cnt = len(raw)
    merged: dict[str, dict[str, Any]] = {}
    for item in raw:
        summary = " ".join(str(item.get("summary") or "").strip().split())
        if not summary:
            continue
        key = str(item.get("key") or re.sub(r"\d+", "#", summary.lower())[:140])
        if key not in merged:
            merged[key] = {
                "key": key, "kind": str(item.get("kind") or "lesson"),
                "summary": summary[:260], "count": int(item.get("count") or 1),
                "updated_at": str(item.get("updated_at") or now_iso()),
            }
        else:
            merged[key]["count"] = int(merged[key].get("count") or 1) + int(item.get("count") or 1)
            if str(item.get("updated_at") or "") >= str(merged[key].get("updated_at") or ""):
                merged[key]["updated_at"] = str(item.get("updated_at") or now_iso())
                merged[key]["summary"] = summary[:260]
    mem["lessons"] = sorted(merged.values(), key=lambda x: (int(x.get("count") or 1), str(x.get("updated_at") or "")))[-MAX_LESSONS:]
    save_memory(mem)
    return before_cnt, len(mem["lessons"])


def _relevant_lessons_block(user_prompt: str) -> str:
    mem = load_memory()
    lessons = mem.get("lessons") or []
    if not lessons:
        return ""
    tokens = {t for t in re.findall(r"[a-zA-Z0-9_]{3,}", (user_prompt or "").lower())}
    scored = []
    for item in lessons:
        if not isinstance(item, dict):
            continue
        txt = str(item.get("summary") or "").strip()
        if not txt:
            continue
        overlap = sum(1 for tok in tokens if tok in txt.lower())
        scored.append((overlap * 10 + min(int(item.get("count") or 1), 5), txt))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    top = [txt for _, txt in scored[:4]]
    return "PERSISTENT LESSONS:\n" + "\n".join(f"- {t}" for t in top) if top else ""


def _context_files_block() -> str:
    parts: list[str] = []
    for tag, files in (("EDITABLE", sorted(EDITABLE_FILES)), ("READONLY", sorted(READONLY_FILES))):
        for rel in files:
            try:
                target = safe_resolve(rel)
                if os.path.isfile(target):
                    with open(target, "r", encoding="utf-8", errors="replace") as f:
                        parts.append(f"--- {tag}: {rel} ---\n{f.read()[:8000]}")
            except Exception:
                continue
    return "\n\n".join(parts)


def is_coding_task(text: str) -> bool:
    low = (text or "").lower()
    if "```" in low or "<<<<<<< SEARCH" in text:
        return True
    return any(kw in low for kw in CODING_KEYWORDS)


def select_model_for_prompt(user_text: str, current_model: str) -> str:
    if not AUTO_ROUTE or is_cloud_model(current_model):
        return current_model
    return CODER_MODEL if is_coding_task(user_text) else PRIMARY_MODEL


def ui_width(max_w: int = 104, min_w: int = 62) -> int:
    try:
        cols = shutil.get_terminal_size((104, 36)).columns
    except Exception:
        cols = 104
    return max(min_w, min(cols - 2, max_w))


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text or "")


def _char_width(ch: str) -> int:
    code = ord(ch)
    if code < 0x2E80:
        return 1
    if 0x1100 <= code <= 0x115F or 0x2E80 <= code <= 0xA4CF or 0xAC00 <= code <= 0xD7A3 or 0xF900 <= code <= 0xFAFF:
        return 2
    return 1


def vis_len(text: str) -> int:
    plain = strip_ansi(text)
    return sum(_char_width(ch) for ch in plain)


def _clip_ansi(text: str, max_cols: int) -> str:
    if max_cols <= 0:
        return ""
    out: list[str] = []
    used = 0
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "\x1b":
            m = re.match(r"\x1b\[[0-9;]*[A-Za-z]", text[i:])
            if m:
                out.append(m.group(0))
                i += len(m.group(0))
                continue
        ch = text[i]
        cw = _char_width(ch)
        if used + cw > max_cols - 1:
            out.append("…")
            break
        out.append(ch)
        used += cw
        i += 1
    out.append(RESET)
    return "".join(out)


def enable_vt() -> None:
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            for std_id in (-11, -12):
                h = k32.GetStdHandle(std_id)
                mode = ctypes.c_ulong()
                if k32.GetConsoleMode(h, ctypes.byref(mode)):
                    k32.SetConsoleMode(h, mode.value | 0x0004)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _pill(label: str, fg: str, bg: str = PILL_DARK) -> str:
    return f"{bg}{fg}{BOLD} {label} {RESET}"


def _box_row(content: str, inner_w: int, border: str = BORDER_FG) -> str:
    vis = vis_len(content)
    if vis <= inner_w:
        return f"  {border}│{RESET}{content}{' ' * (inner_w - vis)}{border}│{RESET}"
    clipped = _clip_ansi(content, inner_w)
    cvis = vis_len(clipped)
    return f"  {border}│{RESET}{clipped}{' ' * max(0, inner_w - cvis)}{border}│{RESET}"


def render_startup_banner(active_model: str, status_tag: str = "READY") -> None:
    w = ui_width(max_w=104, min_w=62)
    inner_w = w - 4
    ts = now_clock()

    is_cloud = is_cloud_model(active_model)
    mode_pill = _pill("CLOUD", CYAN, PANEL_BG) if is_cloud else _pill("LOCAL", ROSE, PANEL_BG)
    route_pill = _pill("AUTO", GREEN, PANEL_BG) if AUTO_ROUTE else _pill("MANUAL", YELLOW, PANEL_BG)

    top_1 = f"  {BORDER_FG}╭{'─' * inner_w}╮{RESET}"
    bot_1 = f"  {BORDER_FG}╰{'─' * inner_w}╯{RESET}"

    hdr_left = f"  {RED}{BOLD}◆ {APP_NAME}{RESET} {ROSE}{BOLD}{VERSION_LABEL}{RESET}  {mode_pill} {route_pill}"
    hdr_right = f"{DIM}{SLATE}{status_tag.lower()} · {ts}{RESET}  "
    gap = max(1, inner_w - vis_len(hdr_left) - vis_len(hdr_right))
    hdr_row = f"  {BORDER_FG}│{RESET}{hdr_left}{' ' * gap}{hdr_right}{BORDER_FG}│{RESET}"

    ctx_count = len(EDITABLE_FILES) + len(READONLY_FILES)
    sub = (
        f"  {SLATE}model{RESET} {WHITE}{BOLD}{active_model}{RESET}"
        f"  {BORDER_SOFT}│{RESET}  {SLATE}dir{RESET} {CODE_FG}{AGENT_DIR}{RESET}"
        f"  {BORDER_SOFT}│{RESET}  {SLATE}ctx{RESET} {GREEN if ctx_count else SLATE}{ctx_count}{RESET}"
    )

    top_2 = f"  {BORDER_SOFT}╭{'─' * inner_w}╮{RESET}"
    sep_2 = f"  {BORDER_SOFT}├{'─' * inner_w}┤{RESET}"
    bot_2 = f"  {BORDER_SOFT}╰{'─' * inner_w}╯{RESET}"

    models_row = (
        f"  {ROSE}{BOLD}MODELS{RESET}  {CODE_FG}{PRIMARY_MODEL}{RESET} {DIM}{SLATE}base{RESET}"
        f"  {BORDER_SOFT}·{RESET}  {CYAN}{CODER_MODEL}{RESET} {DIM}{SLATE}coder{RESET}"
        f"  {BORDER_SOFT}·{RESET}  {ROSE}{FALLBACK_MODEL}{RESET} {DIM}{SLATE}fallback{RESET}"
    )
    prompt_row = (
        f"  {GREEN}{BOLD}PROMPT{RESET}  {WHITE}/prompt{RESET}"
        f"  {BORDER_SOFT}-{RESET}  {SLATE}opens prompt editor window for larger prompts{RESET}"
    )
    files_row = (
        f"  {ROSE}{BOLD}FILES{RESET}   {WHITE}/add [file]{RESET} {DIM}{SLATE}edit{RESET}"
        f"  {WHITE}/read <file>{RESET} {DIM}{SLATE}ro{RESET}"
        f"  {WHITE}/drop [file]{RESET}  {WHITE}/files{RESET}  {WHITE}/map{RESET}"
    )
    code_row = (
        f"  {ROSE}{BOLD}CODE{RESET}    {WHITE}/apply{RESET}  {WHITE}/test{RESET}"
        f"  {WHITE}/diff{RESET}  {WHITE}/undo{RESET}  {WHITE}/commit{RESET}"
    )
    mode_row = (
        f"  {ROSE}{BOLD}MODE{RESET}    {WHITE}/auto{RESET}  {WHITE}/coder{RESET}"
        f"  {WHITE}/model <name>{RESET}  {WHITE}/clear{RESET}  {WHITE}/help{RESET}  {WHITE}/exit{RESET}"
    )

    print("\n".join([
        "",
        top_1,
        hdr_row,
        _box_row(sub, inner_w, BORDER_FG),
        bot_1,
        top_2,
        _box_row(models_row, inner_w, BORDER_SOFT),
        sep_2,
        _box_row(prompt_row, inner_w, BORDER_SOFT),
        _box_row(files_row, inner_w, BORDER_SOFT),
        _box_row(code_row, inner_w, BORDER_SOFT),
        _box_row(mode_row, inner_w, BORDER_SOFT),
        bot_2,
        "",
    ]), flush=True)


def ui_badge(tag: str, color: str, detail: str = "") -> None:
    ts = now_clock()
    w = ui_width()
    step_part = f"{_format_step_tag(ACTIVE_STEP_TAG)} " if ACTIVE_STEP_TAG else ""
    left = f"  {CARD_ACCENT}▸{RESET} {PANEL_BG}{color}{BOLD} {tag:<10} {RESET} {DIM}{SLATE}{ts}{RESET} {step_part}"
    if detail:
        max_det = max(16, w - vis_len(left) - 2)
        trimmed = detail if vis_len(detail) <= max_det else _clip_ansi(detail, max_det)
        print(f"{left}{WHITE}{trimmed}{RESET}", flush=True)
    else:
        print(left, flush=True)


def wrap_plain_line(text: str, width: int, indent: str = "", subsequent_indent: str = "") -> list[str]:
    if not text:
        return [indent]
    lines: list[str] = []
    cur = ""
    for word in text.split(" "):
        if not cur:
            cur = indent + word
        else:
            cand = f"{cur} {word}"
            if vis_len(cand) <= width:
                cur = cand
            else:
                lines.append(cur)
                cur = (subsequent_indent or indent) + word
    if cur:
        lines.append(cur)
    return lines or [indent]


def format_inline_markdown(line: str) -> str:
    line = re.sub(r"`([^`]+)`", lambda m: f"{CODE_BG}{CODE_FG} {m.group(1)} {RESET}", line)
    line = re.sub(r"\*\*([^*]+)\*\*", lambda m: f"{BOLD}{ROSE}{m.group(1)}{RESET}", line)
    return line


def render_response_card(model_name: str, content: str) -> None:
    w = ui_width()
    inner_w = max(58, w - 4)
    ts = now_clock()
    top_rule = f"  {BORDER_FG}╭{'─' * inner_w}╮{RESET}"
    mid_rule = f"  {BORDER_SOFT}├{'─' * inner_w}┤{RESET}"
    bot_rule = f"  {BORDER_FG}╰{'─' * inner_w}╯{RESET}"
    hdr_left = f"  {RED}{BOLD}◆ {VERSION}{RESET} {CRIMSON}//{RESET} {WHITE}{BOLD}{model_name}{RESET}"
    hdr_right = f"{GREEN}●{RESET} {DIM}{SLATE}{ts}{RESET}  "
    gap = max(1, inner_w - vis_len(hdr_left) - vis_len(hdr_right))
    hdr_line = f"  {BORDER_FG}│{RESET}{hdr_left}{' ' * gap}{hdr_right}{BORDER_FG}│{RESET}"
    print(f"\n{top_rule}\n{hdr_line}\n{mid_rule}", flush=True)

    in_code = False
    text_width = max(36, inner_w - 4)

    def _emit(styled_inner: str) -> None:
        print(_box_row(f" {styled_inner}", inner_w, BORDER_FG), flush=True)

    _emit("")
    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            if in_code:
                lang = (stripped[3:].strip() or "code").lower()
                _emit(f"{PANEL_BG}{ROSE}{BOLD} ▸ {lang} {RESET}")
            else:
                _emit(f"{BORDER_SOFT}{'─' * min(36, text_width - 2)}{RESET}")
            continue
        if in_code:
            code_line = raw_line.replace("\t", "    ")
            max_code = max(16, text_width - 4)
            for i in range(0, max(1, len(code_line)), max_code):
                _emit(f"{CODE_BG}{CODE_FG} {code_line[i:i+max_code]} {RESET}")
            continue
        if not stripped:
            _emit("")
            continue
        if stripped in ("<<<<<<< SEARCH", "=======", ">>>>>>> REPLACE"):
            col = YELLOW if "SEARCH" in stripped else (GREEN if "REPLACE" in stripped else ROSE)
            _emit(f"{PANEL_BG}{col}{BOLD} {stripped} {RESET}")
            continue
        hm = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if hm:
            for wl in wrap_plain_line(format_inline_markdown(hm.group(2).strip()), text_width, indent=f"{RED}{BOLD}▸ ", subsequent_indent="  "):
                _emit(f"{wl}{RESET}")
            continue
        bm = re.match(r"^(\s*)[*\-•]\s+(.*)$", raw_line)
        if bm:
            indent_spaces = "  " * (len(bm.group(1)) // 2)
            for wl in wrap_plain_line(format_inline_markdown(bm.group(2).strip()), text_width, indent=f"{indent_spaces}{RED}•{RESET} ", subsequent_indent=f"{indent_spaces}  "):
                _emit(wl)
            continue
        for wl in wrap_plain_line(format_inline_markdown(stripped), text_width):
            _emit(wl)
    _emit("")
    print(f"{bot_rule}\n", flush=True)


def _format_step_tag(step_tag: str) -> str:
    raw = (step_tag or "").strip()
    if not raw:
        return ""
    m = re.match(r"^S(\d+)/(\d+)$", raw, flags=re.IGNORECASE)
    if not m:
        return f"{GREEN}[{raw}]{RESET}"
    cur, total = int(m.group(1)), int(m.group(2))
    rem = max(0, total - cur)
    color = RED if rem <= 2 else (YELLOW if rem <= 5 else GREEN)
    return f"{color}{BOLD}[Step {cur}/{total}]{RESET}"


BUFFER_SLASH_FRAMES: tuple[str, ...] = ("/", "-", "\\", "|")


def _format_rose_buffer_anim(tick: int, width: int = 6) -> str:
    w = max(4, width)
    pos = tick % w
    slash_ch = BUFFER_SLASH_FRAMES[tick % len(BUFFER_SLASH_FRAMES)]
    cells = [
        f"{ROSE}{BOLD}{slash_ch}{RESET}" if i == pos else (f"{MAGENTA}·{RESET}" if abs(i - pos) == 1 else f"{DIM}{ROSE}·{RESET}")
        for i in range(w)
    ]
    return f"{ROSE}{BOLD}[{RESET}{''.join(cells)}{ROSE}{BOLD}]{RESET}"


class ThinkingSpinner:
    def __init__(self, label: Optional[str] = None, style_index: Optional[int] = None) -> None:
        self.label = (label or "Working...").strip()
        self.start = time.monotonic()
        self.stop_event = threading.Event()
        self.idx = 0 if style_index is None else (style_index % len(BUFFER_SLASH_FRAMES))
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _render_frame(self) -> None:
        elapsed = time.monotonic() - self.start
        step_part = f"{_format_step_tag(ACTIVE_STEP_TAG)} " if ACTIVE_STEP_TAG else ""
        stall_part = f" {YELLOW}{BOLD}[SLOW {elapsed:.0f}s]{RESET}" if elapsed >= STALL_WARN_SEC else f" {DIM}{SLATE}({elapsed:.1f}s){RESET}"
        sys.stdout.write(f"\r\033[2K  {CARD_ACCENT}│{RESET} {_format_rose_buffer_anim(self.idx, 6)} {step_part}{WHITE}{self.label}{RESET}{stall_part}")
        sys.stdout.flush()

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            self._render_frame()
            self.idx += 1
            time.sleep(0.11)

    def start_ui(self) -> None:
        self._render_frame()
        self.thread.start()

    def stop_ui(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=1.0)
        sys.stdout.write("\r\033[2K")
        sys.stdout.flush()


def _prompt_via_editor(initial_text: str = "") -> Optional[str]:
    ensure_workspace()
    tmp_path = os.path.join(TMP_DIR, "prompt_input.txt")
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(initial_text)
        npp = shutil.which("notepad++") or shutil.which("notepad++.exe")
        if npp:
            subprocess.run([npp, tmp_path], check=False)
        else:
            subprocess.run(["notepad.exe", tmp_path], check=False)
        with open(tmp_path, "r", encoding="utf-8", errors="replace") as f:
            val = f.read().strip()
        return val or None
    except Exception:
        return None
    finally:
        try:
            if os.path.isfile(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


def open_prompt_window(title: str = f"{VERSION} // PROMPT", initial_text: str = "") -> Optional[str]:
    if tk is None:
        return _prompt_via_editor(initial_text)
    submitted: dict[str, Any] = {"text": None}
    try:
        root = tk.Tk()
    except Exception:
        return _prompt_via_editor(initial_text)

    root.title(title)
    root.geometry("1040x680")
    root.minsize(720, 420)
    root.configure(bg="#09090B")
    root.attributes("-topmost", True)

    font_size = 11
    header = tk.Frame(root, bg="#16090C", padx=14, pady=10, highlightbackground="#5C161A", highlightthickness=1)
    header.pack(fill="x", padx=14, pady=(14, 0))
    tk.Label(
        header,
        text="◆ PROMPT EDITOR  ·  Ctrl+Enter = Send  ·  Esc = Cancel",
        bg="#16090C",
        fg="#FB7185",
        font=("Consolas", 10, "bold"),
    ).pack(side="left")

    stats_lbl = tk.Label(header, text="0 chars · 0 lines · 11pt", bg="#16090C", fg="#94A3B8", font=("Consolas", 9))
    stats_lbl.pack(side="right")

    editor_wrap = tk.Frame(root, bg="#09090B", highlightbackground="#5C161A", highlightthickness=1)
    editor_wrap.pack(fill="both", expand=True, padx=14, pady=10)

    y_scroll = tk.Scrollbar(editor_wrap, orient="vertical", bg="#16090C", troughcolor="#09090B")
    y_scroll.pack(side="right", fill="y")

    text_box = tk.Text(
        editor_wrap,
        bg="#09090B",
        fg="#F8FAFC",
        insertbackground="#EF4444",
        selectbackground="#7F1D1D",
        selectforeground="#FFFFFF",
        font=("Consolas", font_size),
        wrap="word",
        undo=True,
        relief="flat",
        padx=14,
        pady=12,
        yscrollcommand=y_scroll.set,
    )
    text_box.pack(side="left", fill="both", expand=True)
    y_scroll.config(command=text_box.yview)

    if initial_text:
        text_box.insert("1.0", initial_text)

    def _update_stats(_event=None) -> None:
        raw = text_box.get("1.0", "end-1c")
        lines = 0 if not raw else raw.count("\n") + 1
        stats_lbl.config(text=f"{len(raw)} chars · {lines} lines · {font_size}pt")

    def _zoom(delta: int) -> str:
        nonlocal font_size
        font_size = max(9, min(22, font_size + delta))
        text_box.configure(font=("Consolas", font_size))
        _update_stats()
        return "break"

    def _load_file() -> None:
        if filedialog is None:
            return
        fp = filedialog.askopenfilename(initialdir=AGENT_DIR, title="Load text into prompt")
        if fp:
            try:
                with open(fp, "r", encoding="utf-8", errors="replace") as f:
                    text_box.insert("end", f.read())
                _update_stats()
            except Exception:
                pass

    def _clear_box() -> None:
        text_box.delete("1.0", "end")
        _update_stats()

    def _send(_event=None) -> str:
        val = text_box.get("1.0", "end-1c").strip()
        submitted["text"] = val or None
        root.destroy()
        return "break"

    def _cancel(_event=None) -> str:
        root.destroy()
        return "break"

    text_box.bind("<KeyRelease>", _update_stats)
    text_box.bind("<Control-Return>", _send)
    text_box.bind("<Control-plus>", lambda _e: _zoom(1))
    text_box.bind("<Control-minus>", lambda _e: _zoom(-1))
    text_box.bind("<Escape>", _cancel)

    footer = tk.Frame(root, bg="#09090B", padx=14)
    footer.pack(fill="x", pady=(0, 14))
    btn_style = {"bg": "#16090C", "fg": "#F8FAFC", "activebackground": "#3B0D12", "activeforeground": "#FFFFFF", "relief": "flat", "highlightbackground": "#5C161A", "highlightthickness": 1}
    tk.Button(footer, text="A-", command=lambda: _zoom(-1), padx=10, pady=6, **btn_style).pack(side="left", padx=(0, 6))
    tk.Button(footer, text="A+", command=lambda: _zoom(1), padx=10, pady=6, **btn_style).pack(side="left", padx=(0, 6))
    tk.Button(footer, text="Load File", command=_load_file, padx=12, pady=6, **btn_style).pack(side="left", padx=(0, 6))
    tk.Button(footer, text="Clear", command=_clear_box, padx=12, pady=6, **btn_style).pack(side="left")

    tk.Button(footer, text="Cancel (Esc)", command=_cancel, padx=14, pady=6, **btn_style).pack(side="right", padx=(8, 0))
    tk.Button(footer, text="Send (Ctrl+Enter)", command=_send, bg="#DC2626", fg="#FFFFFF", activebackground="#EF4444", activeforeground="#FFFFFF", relief="flat", padx=18, pady=6).pack(side="right")

    _update_stats()
    text_box.focus_set()
    root.mainloop()
    return submitted["text"]


def pick_workspace_file(title: str = "Select file for context") -> Optional[str]:
    if filedialog is None or tk is None:
        return None
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        fp = filedialog.askopenfilename(initialdir=AGENT_DIR, title=title)
        root.destroy()
        if not fp:
            return None
        abs_fp = os.path.abspath(fp)
        root_abs = os.path.abspath(AGENT_DIR)
        if os.path.commonpath([root_abs, abs_fp]) == root_abs:
            return os.path.relpath(abs_fp, root_abs).replace("\\", "/")
        return abs_fp
    except Exception:
        return None


def safe_resolve(filepath: str, allow_subdirs: bool = True) -> str:
    ensure_workspace()
    cleaned = str(filepath or "").strip().strip('"').strip("'").replace("/", "\\")
    if not cleaned:
        raise ValueError("Invalid filepath.")
    root_abs = os.path.abspath(AGENT_DIR)
    if os.path.isabs(cleaned) or re.match(r"^[a-zA-Z]:", cleaned):
        abs_cand = os.path.abspath(cleaned)
        if os.path.commonpath([root_abs, abs_cand]) == root_abs and abs_cand != root_abs:
            return abs_cand
        raise ValueError(f"Blocked path outside workspace {AGENT_DIR}: {filepath}")
    parts = [p for p in cleaned.split("\\") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        raise ValueError("Path traversal blocked.")
    if not allow_subdirs and len(parts) > 1:
        raise ValueError("Subdirectories not allowed.")
    target = os.path.abspath(os.path.join(root_abs, *parts))
    if os.path.commonpath([root_abs, target]) != root_abs or target == root_abs:
        raise ValueError(f"Blocked path outside {AGENT_DIR}")
    return target


def _write_file_utf8_nobom(target: str, normalized_content: str, newline_mode: str = "\n") -> tuple[bool, str]:
    os.makedirs(os.path.dirname(target), exist_ok=True)
    text_to_write = normalized_content.replace("\r\n", "\n")
    if newline_mode == "\r\n":
        text_to_write = text_to_write.replace("\n", "\r\n")
    with open(target, "w", encoding="utf-8", newline="") as f:
        f.write(text_to_write)
    return True, "written (UTF-8)"


def verify_python_script(target: str) -> tuple[bool, str]:
    chk = subprocess.run(
        [sys.executable, "-m", "py_compile", target],
        cwd=AGENT_DIR, capture_output=True, text=True, timeout=10,
        creationflags=NO_WINDOW, startupinfo=_hidden_startupinfo(),
    )
    if chk.returncode != 0:
        err = (chk.stderr or chk.stdout or "").strip()
        ui_badge("COMPILE ERR", RED, err)
        record_lesson("compile_error", f"{os.path.basename(target)} py_compile error: {err[:160]}")
        return False, f"py_compile failed:\n{err}"
    ui_badge("COMPILE OK", GREEN, os.path.basename(target))
    return True, "OK"


def _run_git(args: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=AGENT_DIR, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
            creationflags=NO_WINDOW, startupinfo=_hidden_startupinfo(),
        )
        return proc.returncode, ((proc.stdout or "") + (proc.stderr or "")).strip()
    except Exception as exc:
        return 1, str(exc)


def auto_commit_edits(reason: str) -> str:
    if not AUTO_COMMIT:
        return "auto-commit OFF"
    code, _ = _run_git(["rev-parse", "--is-inside-work-tree"])
    if code != 0:
        return "not a git repo"
    _, status_out = _run_git(["status", "--porcelain"])
    if not status_out.strip():
        return "no changes"
    _run_git(["add", "-A"])
    msg = f"agent(v2): {(reason or 'edit').strip()[:64]}"
    c_code, c_out = _run_git(["commit", "-m", msg])
    if c_code == 0:
        ui_badge("GIT COMMIT", GREEN, msg)
        return f"committed: {msg}"
    return c_out


def apply_search_replace_blocks(text: str) -> dict[str, Any]:
    applied, failed = [], []
    for m in SEARCH_REPLACE_RE.finditer(text or ""):
        rel = m.group("path").strip().strip("`")
        search, replace = m.group("search"), m.group("replace")
        try:
            target = safe_resolve(rel)
        except Exception as exc:
            failed.append(f"{rel}: {exc}")
            continue
        if not os.path.isfile(target):
            failed.append(f"{rel}: file not found")
            continue
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            original = f.read()
        if search not in original:
            failed.append(f"{rel}: SEARCH block not matched")
            continue
        updated = original.replace(search, replace, 1)
        _write_file_utf8_nobom(target, updated, "\r\n" if target.lower().endswith(".bat") else "\n")
        applied.append(rel)
        if rel not in LAST_EDITED_FILES:
            LAST_EDITED_FILES.append(rel)
        ui_badge("S/R PATCH", GREEN, rel)
        if target.lower().endswith(".py"):
            verify_python_script(target)
    if applied:
        auto_commit_edits(", ".join(applied))
    return {"applied": applied, "failed": failed}


def build_system_prompt(model_name: str, user_prompt: str = "") -> str:
    lessons_txt = _relevant_lessons_block(user_prompt)
    lessons_section = f"\n\n{lessons_txt}" if lessons_txt else ""
    rmap = build_repo_map(max_files=80)
    ctx_files = _context_files_block()
    ctx_section = f"\n\n{ctx_files}" if ctx_files else ""
    return (
        f"You are {VERSION}, an autonomous local coding & system execution agent running on {model_name}.\n"
        f"Workspace: {AGENT_DIR}\n\n{rmap}{ctx_section}\n\n"
        f"EDITING PROTOCOL:\n"
        f"1. Prefer `patch_file` or `apply_search_replace` (`<<<<<<< SEARCH` / `=======` / `>>>>>>> REPLACE`).\n"
        f"2. Use `write_file` for new files or full rewrites.\n"
        f"3. Verify Python edits with `run_tests` or `run_smoke_check`.{lessons_section}"
    )


def read_file(filename: str) -> str:
    target = safe_resolve(filename)
    if not os.path.exists(target):
        return f"NOT FOUND: {filename}"
    if os.path.isdir(target):
        return "DIR:\n" + "\n".join(sorted(os.listdir(target))[:100])
    with open(target, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return text[:MAX_FILE_READ_CHARS] + ("\n... [truncated] ..." if len(text) > MAX_FILE_READ_CHARS else "")


def patch_file(filename: str, old_text: str, new_text: str) -> str:
    target = safe_resolve(filename)
    if not os.path.isfile(target):
        return f"NOT FOUND: {filename}"
    rel = os.path.relpath(target, AGENT_DIR).replace("\\", "/")
    with open(target, "r", encoding="utf-8", errors="replace") as f:
        original = f.read()
    count = original.count(old_text)
    if count != 1:
        return f"ERROR: Snippet matched {count} times."
    updated = original.replace(old_text, new_text, 1)
    _write_file_utf8_nobom(target, updated, "\r\n" if target.lower().endswith(".bat") else "\n")
    ui_badge("PATCH", GREEN, rel)
    if target.lower().endswith(".py"):
        ok, msg = verify_python_script(target)
        if not ok:
            return f"PATCHED {rel}, verification failed: {msg}"
    auto_commit_edits(f"patch {rel}")
    return f"OK: patched {rel}"


def write_file(filename: str, content: str) -> str:
    target = safe_resolve(filename)
    rel = os.path.relpath(target, AGENT_DIR).replace("\\", "/")
    _write_file_utf8_nobom(target, content, "\r\n" if target.lower().endswith(".bat") else "\n")
    ui_badge("WRITE", GREEN, rel)
    if target.lower().endswith(".py"):
        ok, msg = verify_python_script(target)
        if not ok:
            return f"WROTE {rel}, verification failed: {msg}"
    auto_commit_edits(f"write {rel}")
    return f"OK: wrote {rel}"


def search_in_files(query: str, subdir: str = ".") -> str:
    base_dir = AGENT_DIR if subdir in ("", ".", "./", ".\\") else safe_resolve(subdir)
    q_low = (query or "").lower()
    hits: list[str] = []
    for root, dirs, files in os.walk(base_dir):
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
        for fn in sorted(files):
            if os.path.splitext(fn)[1].lower() in SKIP_EXTENSIONS:
                continue
            full_p = os.path.join(root, fn)
            try:
                if os.path.getsize(full_p) > MAX_SEARCH_FILE_BYTES:
                    continue
                with open(full_p, "r", encoding="utf-8", errors="ignore") as f:
                    for line_no, line in enumerate(f, start=1):
                        if q_low in line.lower():
                            hits.append(f"{os.path.relpath(full_p, AGENT_DIR)}:{line_no}: {line.strip()[:160]}")
                            if len(hits) >= MAX_SEARCH_MATCHES:
                                return "\n".join(hits)
            except Exception:
                continue
    return "\n".join(hits) if hits else "No matches found."


def run_tests(target: str = ".") -> str:
    py_files = []
    for root, dirs, files in os.walk(AGENT_DIR):
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
        for fn in sorted(files):
            if fn.endswith(".py"):
                py_files.append(os.path.join(root, fn))
    for pf in py_files[:60]:
        ok, msg = verify_python_script(pf)
        if not ok:
            return f"FAIL (py_compile): {msg}"
    res = _run_hidden_shell_command(f'"{sys.executable}" -m pytest -q', cwd=AGENT_DIR, timeout=45)
    if res.returncode == 5 or "no module named pytest" in (res.stderr or "").lower():
        res = _run_hidden_shell_command(f'"{sys.executable}" -m unittest discover -s . -q', cwd=AGENT_DIR, timeout=45)
    verdict = "PASS" if res.returncode in (0, 5) else "FAIL"
    return f"VERDICT={verdict}\nexit={res.returncode}\n{(res.stdout + res.stderr).strip()[:2200]}"


def run_command(command: str, timeout: int = DEFAULT_CMD_TIMEOUT_SEC) -> str:
    lowered = (command or "").lower()
    if any(b in lowered for b in HARD_BLOCKED_COMMANDS + BLOCKED_SUBSTRINGS):
        return "ERROR: Blocked unsafe command."
    res = _run_hidden_shell_command(command, cwd=AGENT_DIR, timeout=max(5, min(int(timeout or DEFAULT_CMD_TIMEOUT_SEC), 240)))
    return f"exit={res.returncode}\n{(res.stdout + res.stderr).strip()[:MAX_COMMAND_OUTPUT_CHARS]}"


TOOL_MAP: dict[str, Callable[..., str]] = {
    "repo_map": lambda force=False: build_repo_map(120, bool(force)),
    "read_file": read_file,
    "patch_file": patch_file,
    "write_file": write_file,
    "apply_search_replace": lambda diff_text: json.dumps(apply_search_replace_blocks(diff_text), ensure_ascii=False),
    "search_in_files": search_in_files,
    "run_tests": run_tests,
    "run_command": run_command,
}


def _call_llm(model_name: str, messages: list[dict[str, Any]], tools: Optional[list[Callable[..., Any]]], spinner_style: int = 0) -> Any:
    spinner = ThinkingSpinner(label=f"{model_name}...", style_index=spinner_style)
    spinner.start_ui()
    try:
        if is_cloud_model(model_name):
            if not LITELLM_AVAILABLE:
                raise RuntimeError("litellm not installed. Run: pip install litellm")
            norm = []
            for m in messages:
                if isinstance(m, dict):
                    norm.append({"role": m.get("role", "user"), "content": str(m.get("content") or "")})
                else:
                    norm.append({"role": getattr(m, "role", "assistant"), "content": str(getattr(m, "content", "") or "")})
            res = litellm.completion(model=model_name, messages=norm, temperature=0.0, max_tokens=NUM_PREDICT)
            txt = res.choices[0].message.content or ""
            return SimpleNamespace(message=SimpleNamespace(role="assistant", content=txt, tool_calls=[]))

        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "tools": tools,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {"temperature": 0.0, "repeat_penalty": 1.05, "num_ctx": NUM_CTX, "num_predict": NUM_PREDICT},
            "think": False,
        }
        if "timeout" in chat.__code__.co_varnames:
            kwargs["timeout"] = OLLAMA_CALL_TIMEOUT_SEC
        return chat(**kwargs)
    finally:
        spinner.stop_ui()


def _prune_messages(messages: list[dict[str, Any]], max_msgs: int = MAX_CONTEXT_MESSAGES) -> list[dict[str, Any]]:
    if len(messages) <= max_msgs:
        return messages
    return [messages[0], *messages[-(max_msgs - 1) :]]


def run_with_model(model_name: str, base_messages: list[dict[str, Any]], allow_fallback: bool) -> tuple[bool, list[dict[str, Any]]]:
    global ACTIVE_STEP_TAG
    last_user = next((str(m.get("content") or "") for m in reversed(base_messages) if isinstance(m, dict) and m.get("role") == "user"), "")
    working = _prune_messages([dict(m) if isinstance(m, dict) else m for m in base_messages])
    working[0] = {"role": "system", "content": build_system_prompt(model_name, last_user)}
    seen_calls: set[str] = set()
    tools_supported = not is_cloud_model(model_name)

    try:
        for step in range(MAX_AGENT_STEPS):
            ACTIVE_STEP_TAG = f"S{step + 1}/{MAX_AGENT_STEPS}"
            use_tools = tools_supported and (step < MAX_AGENT_STEPS - 1)
            try:
                resp = _call_llm(model_name, working, list(TOOL_MAP.values()) if use_tools else None, spinner_style=step)
            except Exception as exc:
                if use_tools and "does not support tools" in str(exc).lower():
                    tools_supported = False
                    continue
                render_response_card(model_name, f"Model error: {exc}")
                return True, working
            msg = resp.message
            tool_calls = list(getattr(msg, "tool_calls", None) or []) if use_tools else []
            content = (getattr(msg, "content", None) or "").strip()
            if allow_fallback and step == 0 and not tool_calls and any(re.search(p, content.lower()) for p in REFUSAL_PATTERNS):
                return False, base_messages
            working.append(msg)
            if not tool_calls:
                if content:
                    if "<<<<<<< SEARCH" in content and ">>>>>>> REPLACE" in content:
                        apply_search_replace_blocks(content)
                    render_response_card(model_name, content)
                return True, _prune_messages(working)
            for tc in tool_calls:
                fn_name = tc.function.name
                raw_args = tc.function.arguments or {}
                if isinstance(raw_args, str):
                    try:
                        raw_args = json.loads(raw_args)
                    except Exception:
                        raw_args = {}
                sig = hashlib.sha1(f"{fn_name}:{json.dumps(raw_args, sort_keys=True, default=str)}".encode()).hexdigest()
                if sig in seen_calls:
                    working.append({"role": "tool", "tool_name": fn_name, "content": "Duplicate tool call blocked."})
                    continue
                seen_calls.add(sig)
                fn = TOOL_MAP.get(fn_name)
                try:
                    result = fn(**raw_args) if fn else f"ERROR: Unknown tool {fn_name}"
                except Exception as exc:
                    result = f"ERROR: {exc}"
                working.append({"role": "tool", "tool_name": fn_name, "content": str(result)})
        return True, _prune_messages(working)
    finally:
        ACTIVE_STEP_TAG = ""


def agent_turn(messages: list[dict[str, Any]], active_model: str) -> list[dict[str, Any]]:
    last_user = next((str(m.get("content") or "") for m in reversed(messages) if isinstance(m, dict) and m.get("role") == "user"), "")
    target_model = select_model_for_prompt(last_user, active_model)
    if target_model != active_model:
        ui_badge("AUTO ROUTE", CYAN, f"{active_model} -> {target_model}")
    ok, updated = run_with_model(target_model, messages, allow_fallback=(target_model != FALLBACK_MODEL))
    if ok:
        return updated
    ui_badge("FALLBACK", YELLOW, f"{target_model} -> {FALLBACK_MODEL}")
    _, updated2 = run_with_model(FALLBACK_MODEL, messages, allow_fallback=False)
    return updated2


def main() -> None:
    global AUTO_ROUTE, AUTO_COMMIT
    enable_vt()
    ensure_workspace()
    active_model = PRIMARY_MODEL
    messages: list[dict[str, Any]] = [{"role": "system", "content": build_system_prompt(active_model)}]
    render_startup_banner(active_model)

    if len(sys.argv) > 1:
        prompt = " ".join(sys.argv[1:]).strip()
        if prompt:
            messages.append({"role": "user", "content": prompt})
            agent_turn(messages, active_model)
        return

    while True:
        try:
            raw_in = input(f"\n  {CARD_ACCENT}│{RESET} {RED}{BOLD}YOU{RESET} {ROSE}»{RESET} ")
        except (EOFError, KeyboardInterrupt):
            print(f"\n{RED}{BOLD}{VERSION} offline.{RESET}", flush=True)
            break
        user_in = raw_in.strip()
        if not user_in:
            continue
        low_in = re.sub(r"\s+", " ", user_in.lower()).strip()
        if low_in in ("/exit", "exit", "quit"):
            break
        if low_in == "/help":
            render_startup_banner(active_model, status_tag="HELP")
            continue
        if low_in == "/prompt":
            prompt_txt = open_prompt_window()
            if not prompt_txt:
                ui_badge("PROMPT", SLATE, "cancelled")
                continue
            user_in = prompt_txt
        if low_in == "/add" or low_in.startswith("/add "):
            f = user_in[4:].strip() if low_in.startswith("/add ") else (pick_workspace_file("Add editable file") or "")
            if not f:
                ui_badge("ADD CTX", SLATE, "cancelled"); continue
            EDITABLE_FILES.add(f); READONLY_FILES.discard(f)
            ui_badge("EDIT CTX", GREEN, f); continue
        if low_in.startswith("/read "):
            f = user_in[6:].strip()
            READONLY_FILES.add(f)
            ui_badge("READ CTX", CYAN, f); continue
        if low_in == "/drop" or low_in.startswith("/drop "):
            f = user_in[5:].strip() if low_in.startswith("/drop ") else ""
            if not f:
                EDITABLE_FILES.clear(); READONLY_FILES.clear()
                ui_badge("DROP CTX", YELLOW, "all cleared"); continue
            EDITABLE_FILES.discard(f); READONLY_FILES.discard(f)
            ui_badge("DROP CTX", YELLOW, f); continue
        if low_in == "/files":
            render_response_card(active_model, "EDITABLE:\n- " + ("\n- ".join(sorted(EDITABLE_FILES)) or "(none)") + "\n\nREADONLY:\n- " + ("\n- ".join(sorted(READONLY_FILES)) or "(none)"))
            continue
        if low_in == "/map":
            render_response_card(active_model, build_repo_map(120, force=True)); continue
        if low_in == "/apply":
            last_ai = next((str(getattr(m, "content", "") or (m.get("content") if isinstance(m, dict) else "")) for m in reversed(messages) if (getattr(m, "role", None) == "assistant" or (isinstance(m, dict) and m.get("role") == "assistant"))), "")
            render_response_card(active_model, json.dumps(apply_search_replace_blocks(last_ai), indent=2)); continue
        if low_in == "/diff":
            _, s = _run_git(["diff", "--stat"]); _, d = _run_git(["diff"])
            render_response_card(active_model, (s + "\n\n" + d[:6000]).strip() or "(no diff)"); continue
        if low_in == "/commit" or low_in.startswith("/commit "):
            msg = user_in[7:].strip() or "agent(v2): manual checkpoint"
            _run_git(["add", "-A"]); code, out = _run_git(["commit", "-m", msg])
            ui_badge("GIT" if code == 0 else "GIT ERR", GREEN if code == 0 else RED, out or msg); continue
        if low_in == "/undo":
            code, out = _run_git(["revert", "--no-edit", "HEAD"])
            ui_badge("UNDO" if code == 0 else "UNDO ERR", GREEN if code == 0 else RED, out); continue
        if low_in == "/autocommit":
            AUTO_COMMIT = not AUTO_COMMIT
            ui_badge("AUTOCOMMIT", CYAN, "ON" if AUTO_COMMIT else "OFF"); continue
        if low_in == "/test":
            render_response_card(active_model, run_tests()); continue
        if low_in == "/auto":
            AUTO_ROUTE = not AUTO_ROUTE
            ui_badge("AUTO ROUTE", CYAN, "ON" if AUTO_ROUTE else "OFF"); continue
        if low_in == "/coder":
            AUTO_ROUTE = False; active_model = CODER_MODEL
            ui_badge("MODEL", CYAN, active_model); continue
        if low_in == "/uncensored":
            AUTO_ROUTE = False; active_model = FALLBACK_MODEL
            ui_badge("MODEL", ROSE, active_model); continue
        if low_in == "/heavy":
            AUTO_ROUTE = False; active_model = HEAVY_MODEL
            ui_badge("MODEL", CYAN, active_model); continue
        if low_in.startswith("/model "):
            AUTO_ROUTE = False; active_model = user_in[7:].strip() or active_model
            ui_badge("MODEL", ROSE, active_model); continue
        if low_in == "/clear":
            TASK_PLAN.clear()
            messages = [{"role": "system", "content": build_system_prompt(active_model)}]
            os.system("cls")
            render_startup_banner(active_model, status_tag="CLEARED"); continue
        if low_in == "/memory":
            b, a = consolidate_memory()
            ui_badge("MEMORY", ROSE, f"{a} lessons (was {b})"); continue
        messages.append({"role": "user", "content": user_in})
        try:
            messages = agent_turn(messages, active_model)
        except Exception as exc:
            ui_badge("ERROR", RED, str(exc))


if __name__ == "__main__":
    main()