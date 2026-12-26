"""Git operations helper for status, branch detection, diffs, commits, and safe undo."""

from __future__ import annotations

import os
import subprocess
from typing import Any

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SW_HIDE = getattr(subprocess, "SW_HIDE", 0)
STARTF_USESHOWWINDOW = getattr(subprocess, "STARTF_USESHOWWINDOW", 0)


def _hidden_startupinfo() -> Any:
    if os.name != "nt":
        return None
    si = subprocess.STARTUPINFO()
    if STARTF_USESHOWWINDOW:
        si.dwFlags |= STARTF_USESHOWWINDOW
    si.wShowWindow = SW_HIDE
    return si


def run_git(workspace: str, args: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=workspace,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=NO_WINDOW,
            startupinfo=_hidden_startupinfo(),
        )
        out = ((proc.stdout or "") + (proc.stderr or "")).strip()
        return proc.returncode, out
    except FileNotFoundError:
        return 1, "git not found in PATH"
    except Exception as exc:
        return 1, str(exc)


def is_git_repo(workspace: str) -> bool:
    code, out = run_git(workspace, ["rev-parse", "--is-inside-work-tree"])
    return code == 0 and "true" in out.lower()


def get_branch(workspace: str) -> str:
    if not is_git_repo(workspace):
        return ""
    code, out = run_git(workspace, ["branch", "--show-current"])
    if code == 0 and out:
        return out.splitlines()[0].strip()
    code, out = run_git(workspace, ["rev-parse", "--short", "HEAD"])
    return out.splitlines()[0].strip() if code == 0 and out else ""


def get_status_summary(workspace: str) -> tuple[bool, str, int]:
    """Return (is_repo, branch, dirty_file_count)."""
    if not is_git_repo(workspace):
        return False, "", 0
    branch = get_branch(workspace)
    _, porcelain = run_git(workspace, ["status", "--porcelain"])
    dirty = len([ln for ln in porcelain.splitlines() if ln.strip()])
    return True, branch, dirty


def get_diff(workspace: str, max_chars: int = 12000) -> tuple[str, str]:
    if not is_git_repo(workspace):
        return "", "Not a git repository."
    _, stat = run_git(workspace, ["diff", "--stat"])
    _, patch = run_git(workspace, ["diff"])
    if not patch:
        _, patch = run_git(workspace, ["diff", "--cached"])
    return stat, (patch[:max_chars] if patch else "")


def auto_commit(workspace: str, reason: str, enabled: bool = True) -> tuple[bool, str]:
    if not enabled:
        return False, "auto-commit OFF"
    if not is_git_repo(workspace):
        return False, "not a git repo"
    _, status_out = run_git(workspace, ["status", "--porcelain"])
    if not status_out.strip():
        return False, "no changes"
    run_git(workspace, ["add", "-A"])
    msg = f"agent(v3): {(reason or 'edit').strip()[:72]}"
    code, out = run_git(workspace, ["commit", "-m", msg])
    if code == 0:
        return True, msg
    return False, out


def manual_commit(workspace: str, message: str = "") -> tuple[bool, str]:
    if not is_git_repo(workspace):
        return False, "Not a git repository."
    _, status_out = run_git(workspace, ["status", "--porcelain"])
    if not status_out.strip():
        return False, "Nothing to commit (working tree clean)."
    run_git(workspace, ["add", "-A"])
    msg = (message or "").strip() or "agent(v3): manual checkpoint"
    code, out = run_git(workspace, ["commit", "-m", msg])
    return (code == 0), (msg if code == 0 else out)


def undo_last_commit(workspace: str) -> tuple[bool, str]:
    if not is_git_repo(workspace):
        return False, "Not a git repository."
    code, out = run_git(workspace, ["revert", "--no-edit", "HEAD"])
    return (code == 0), (out or "Reverted HEAD")


def recent_commits(workspace: str, limit: int = 8) -> list[str]:
    if not is_git_repo(workspace):
        return []
    code, out = run_git(workspace, ["log", f"-n{limit}", "--oneline"])
    if code != 0 or not out:
        return []
    return [ln.strip() for ln in out.splitlines() if ln.strip()]
