"""Tool suite for Local Agent V3.0 with safety guardrails, line-ranged reads, fuzzy patching, and multi-runner tests."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any, Callable

from .config import (
    BLOCKED_SUBSTRINGS,
    HARD_BLOCKED_COMMANDS,
    SKIP_DIRS,
    SKIP_EXTENSIONS,
    AgentConfig,
    safe_resolve_path,
)
from .git_ops import auto_commit, get_diff, get_status_summary, _hidden_startupinfo, NO_WINDOW
from .memory import record_lesson
from .repomap import build_repo_map_text

SEARCH_REPLACE_RE = re.compile(
    r"(?:```[^\n]*\n)?(?P<path>[^\n`]+)\n<<<<<<< SEARCH\n(?P<search>.*?)\n=======\n(?P<replace>.*?)\n>>>>>>> REPLACE(?:\n```)?",
    re.DOTALL,
)


def run_hidden_shell_command(cmd_str: str, cwd: str, timeout: int) -> subprocess.CompletedProcess[str]:
    if os.name == "nt":
        return subprocess.run(
            ["cmd.exe", "/d", "/s", "/c", cmd_str],
            shell=False,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=NO_WINDOW,
            startupinfo=_hidden_startupinfo(),
        )
    return subprocess.run(
        cmd_str,
        shell=True,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def write_file_utf8_nobom(target: str, content: str, newline_mode: str = "\n") -> None:
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    text_to_write = content.replace("\r\n", "\n")
    if newline_mode == "\r\n":
        text_to_write = text_to_write.replace("\n", "\r\n")
    with open(target, "w", encoding="utf-8", newline="") as f:
        f.write(text_to_write)


def is_command_blocked(command: str) -> tuple[bool, str]:
    low = (command or "").lower()
    for bad in HARD_BLOCKED_COMMANDS + BLOCKED_SUBSTRINGS:
        if bad in low:
            return True, f"Blocked unsafe command pattern: {bad.strip()}"
    return False, ""


class AgentToolbox:
    """Stateful tool executor bound to the current workspace & config."""

    def __init__(self, workspace: str, cfg: AgentConfig) -> None:
        self.workspace = os.path.abspath(workspace)
        self.cfg = cfg
        self.last_edited_files: list[str] = []

    def set_workspace(self, workspace: str) -> None:
        self.workspace = os.path.abspath(workspace)

    def _track_edit(self, rel: str) -> None:
        if rel not in self.last_edited_files:
            self.last_edited_files.append(rel)

    def verify_python_script(self, target: str) -> tuple[bool, str]:
        chk = subprocess.run(
            [sys.executable, "-m", "py_compile", target],
            cwd=self.workspace,
            capture_output=True,
            text=True,
            timeout=12,
            creationflags=NO_WINDOW,
            startupinfo=_hidden_startupinfo(),
        )
        if chk.returncode != 0:
            err = (chk.stderr or chk.stdout or "").strip()
            record_lesson(
                self.workspace,
                "compile_error",
                f"{os.path.basename(target)} py_compile error: {err[:180]}",
                max_lessons=self.cfg.max_lessons,
            )
            return False, f"py_compile failed:\n{err}"
        return True, "OK"

    # ── Tools exposed to LLM ────────────────────────────────────────────────────

    def repo_map(self, force: bool = False) -> str:
        """Build or refresh the multi-language AST repository map."""
        return build_repo_map_text(self.workspace, max_files=140, force=bool(force))

    def list_files(self, subdir: str = ".") -> str:
        """List files and directories inside a workspace path."""
        target = self.workspace if subdir in ("", ".", "./", ".\\") else safe_resolve_path(self.workspace, subdir)
        if not os.path.isdir(target):
            return f"NOT A DIRECTORY: {subdir}"
        entries = sorted(os.listdir(target))[:150]
        lines = []
        for name in entries:
            full = os.path.join(target, name)
            suffix = "/" if os.path.isdir(full) else ""
            lines.append(f"{name}{suffix}")
        return "\n".join(lines) or "(empty directory)"

    def read_file(self, filename: str, start_line: int | None = None, end_line: int | None = None) -> str:
        """Read a file (optionally a 1-indexed line range) inside the workspace."""
        target = safe_resolve_path(self.workspace, filename)
        if not os.path.exists(target):
            return f"NOT FOUND: {filename}"
        if os.path.isdir(target):
            return "DIR:\n" + "\n".join(sorted(os.listdir(target))[:120])
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            raw = f.read()
        if start_line is not None or end_line is not None:
            lines = raw.splitlines()
            s = max(1, int(start_line or 1))
            e = min(len(lines), int(end_line or len(lines)))
            numbered = [f"{i}: {lines[i - 1]}" for i in range(s, e + 1)]
            out = "\n".join(numbered)
            return f"[{filename} lines {s}-{e} of {len(lines)}]\n" + out[: self.cfg.max_file_read_chars]
        return raw[: self.cfg.max_file_read_chars] + (
            "\n... [truncated] ..." if len(raw) > self.cfg.max_file_read_chars else ""
        )

    def write_file(self, filename: str, content: str) -> str:
        """Create or overwrite a file (UTF-8 without BOM) inside the workspace."""
        target = safe_resolve_path(self.workspace, filename)
        rel = os.path.relpath(target, self.workspace).replace("\\", "/")
        nl = "\r\n" if target.lower().endswith(".bat") else "\n"
        write_file_utf8_nobom(target, content, nl)
        self._track_edit(rel)
        if target.lower().endswith(".py"):
            ok, msg = self.verify_python_script(target)
            if not ok:
                return f"WROTE {rel}, verification failed: {msg}"
        auto_commit(self.workspace, f"write {rel}", enabled=self.cfg.auto_commit)
        return f"OK: wrote {rel} ({len(content)} chars)"

    def patch_file(self, filename: str, old_text: str, new_text: str) -> str:
        """Replace a unique snippet inside an existing file with new_text."""
        target = safe_resolve_path(self.workspace, filename)
        if not os.path.isfile(target):
            return f"NOT FOUND: {filename}"
        rel = os.path.relpath(target, self.workspace).replace("\\", "/")
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            original = f.read()

        count = original.count(old_text)
        updated: str | None = None
        if count == 1:
            updated = original.replace(old_text, new_text, 1)
        elif count == 0:
            # Fuzzy fallback: normalize CRLF/LF and trailing spaces per line
            norm_orig = "\n".join(ln.rstrip() for ln in original.replace("\r\n", "\n").splitlines())
            norm_old = "\n".join(ln.rstrip() for ln in old_text.replace("\r\n", "\n").splitlines())
            if norm_orig.count(norm_old) == 1:
                norm_new = new_text.replace("\r\n", "\n")
                updated = norm_orig.replace(norm_old, norm_new, 1)
            else:
                return "ERROR: Snippet not found (0 matches)."
        else:
            return f"ERROR: Snippet matched {count} times; provide more surrounding context."

        nl = "\r\n" if target.lower().endswith(".bat") else "\n"
        write_file_utf8_nobom(target, updated, nl)
        self._track_edit(rel)
        if target.lower().endswith(".py"):
            ok, msg = self.verify_python_script(target)
            if not ok:
                return f"PATCHED {rel}, verification failed: {msg}"
        auto_commit(self.workspace, f"patch {rel}", enabled=self.cfg.auto_commit)
        return f"OK: patched {rel}"

    def apply_search_replace_blocks(self, text: str) -> dict[str, Any]:
        """Parse and apply multi-file SEARCH/REPLACE blocks."""
        applied: list[str] = []
        failed: list[str] = []
        for m in SEARCH_REPLACE_RE.finditer(text or ""):
            rel = m.group("path").strip().strip("`")
            search, replace = m.group("search"), m.group("replace")
            try:
                target = safe_resolve_path(self.workspace, rel)
            except Exception as exc:
                failed.append(f"{rel}: {exc}")
                continue
            if not os.path.isfile(target):
                failed.append(f"{rel}: file not found")
                continue
            with open(target, "r", encoding="utf-8", errors="replace") as f:
                original = f.read()
            norm_orig = original.replace("\r\n", "\n")
            norm_search = search.replace("\r\n", "\n")
            if norm_search not in norm_orig:
                failed.append(f"{rel}: SEARCH block not matched")
                continue
            updated = norm_orig.replace(norm_search, replace.replace("\r\n", "\n"), 1)
            nl = "\r\n" if target.lower().endswith(".bat") else "\n"
            write_file_utf8_nobom(target, updated, nl)
            norm_rel = os.path.relpath(target, self.workspace).replace("\\", "/")
            applied.append(norm_rel)
            self._track_edit(norm_rel)
            if target.lower().endswith(".py"):
                self.verify_python_script(target)
        if applied:
            auto_commit(self.workspace, ", ".join(applied), enabled=self.cfg.auto_commit)
        return {"applied": applied, "failed": failed}

    def apply_search_replace(self, diff_text: str) -> str:
        """Apply one or more SEARCH/REPLACE edit blocks."""
        return json.dumps(self.apply_search_replace_blocks(diff_text), ensure_ascii=False)

    def search_in_files(self, query: str, subdir: str = ".") -> str:
        """Search for text (case-insensitive substring or regex) across workspace files."""
        base_dir = self.workspace if subdir in ("", ".", "./", ".\\") else safe_resolve_path(self.workspace, subdir)
        q_raw = query or ""
        if not q_raw:
            return "ERROR: Empty search query."
        try:
            pattern = re.compile(q_raw, re.IGNORECASE)
        except re.error:
            pattern = re.compile(re.escape(q_raw), re.IGNORECASE)

        hits: list[str] = []
        for root, dirs, files in os.walk(base_dir):
            dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
            for fn in sorted(files):
                if os.path.splitext(fn)[1].lower() in SKIP_EXTENSIONS:
                    continue
                full_p = os.path.join(root, fn)
                try:
                    if os.path.getsize(full_p) > self.cfg.max_search_file_bytes:
                        continue
                    with open(full_p, "r", encoding="utf-8", errors="ignore") as f:
                        for line_no, line in enumerate(f, start=1):
                            if pattern.search(line):
                                rel = os.path.relpath(full_p, self.workspace).replace("\\", "/")
                                hits.append(f"{rel}:{line_no}: {line.strip()[:160]}")
                                if len(hits) >= self.cfg.max_search_matches:
                                    return "\n".join(hits) + "\n... [max matches reached]"
                except Exception:
                    continue
        return "\n".join(hits) if hits else "No matches found."

    def git_status(self) -> str:
        """Inspect git branch and dirty file count."""
        is_repo, branch, dirty = get_status_summary(self.workspace)
        if not is_repo:
            return "Not a git repository."
        return f"branch={branch} dirty_files={dirty}"

    def git_diff(self) -> str:
        """Return git diff --stat and patch output."""
        stat, patch = get_diff(self.workspace, max_chars=8000)
        return (stat + "\n\n" + patch).strip() or "(no diff)"

    def run_tests(self, target: str = ".") -> str:
        """Compile-check Python files and run the detected test runner (pytest/unittest/npm/go/cargo)."""
        # 1. Python syntax verification
        py_files: list[str] = []
        for root, dirs, files in os.walk(self.workspace):
            dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
            for fn in sorted(files):
                if fn.endswith(".py"):
                    py_files.append(os.path.join(root, fn))
        for pf in py_files[:80]:
            ok, msg = self.verify_python_script(pf)
            if not ok:
                return f"FAIL (py_compile {os.path.basename(pf)}): {msg}"

        # 2. Detect project test runner
        if os.path.isfile(os.path.join(self.workspace, "Cargo.toml")):
            cmd = "cargo test"
        elif os.path.isfile(os.path.join(self.workspace, "go.mod")):
            cmd = "go test ./..."
        elif os.path.isfile(os.path.join(self.workspace, "package.json")):
            cmd = "npm test -- --watchAll=false"
        else:
            cmd = f'"{sys.executable}" -m pytest -q'

        res = run_hidden_shell_command(cmd, cwd=self.workspace, timeout=60)
        if cmd.startswith(f'"{sys.executable}"') and (
            res.returncode == 5 or "no module named pytest" in (res.stderr or "").lower()
        ):
            res = run_hidden_shell_command(
                f'"{sys.executable}" -m unittest discover -s . -q',
                cwd=self.workspace,
                timeout=60,
            )
        verdict = "PASS" if res.returncode in (0, 5) else "FAIL"
        out = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()[:2800]
        return f"VERDICT={verdict}\nrunner={cmd}\nexit={res.returncode}\n{out}"

    def run_command(self, command: str, timeout: int | None = None) -> str:
        """Execute a shell command inside the workspace with safety filtering."""
        blocked, reason = is_command_blocked(command)
        if blocked:
            return f"ERROR: {reason}"
        to = max(5, min(int(timeout or self.cfg.command_timeout), 240))
        res = run_hidden_shell_command(command, cwd=self.workspace, timeout=to)
        out = ((res.stdout or "") + (res.stderr or "")).strip()[: self.cfg.max_command_output_chars]
        return f"exit={res.returncode}\n{out}"

    def as_tool_map(self) -> dict[str, Callable[..., str]]:
        return {
            "repo_map": self.repo_map,
            "list_files": self.list_files,
            "read_file": self.read_file,
            "write_file": self.write_file,
            "patch_file": self.patch_file,
            "apply_search_replace": self.apply_search_replace,
            "search_in_files": self.search_in_files,
            "git_status": self.git_status,
            "git_diff": self.git_diff,
            "run_tests": self.run_tests,
            "run_command": self.run_command,
        }
