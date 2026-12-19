import ast
import datetime
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Callable, Optional
from ollama import chat

try:
    import tkinter as tk
except ImportError:
    tk = None

VERSION_LABEL = "V2.0"
APP_NAME = "LOCAL AGENT"
VERSION = f"{APP_NAME} {VERSION_LABEL}"

PRIMARY_MODEL = "qwen3.5:9b"
CODER_MODEL = "qwen2.5-coder:14b"
FALLBACK_MODEL = "dolphin-llama3:8b"
HEAVY_MODEL = "gemini-4-hydrogen"

AUTO_ROUTE = True
AUTO_COMMIT = os.getenv("LOCAL_AGENT_AUTOCOMMIT", "1").strip() in ("1", "true", "yes")
OPEN_IN_EDITOR = os.getenv("LOCAL_AGENT_OPEN_EDITOR", "0").strip() in ("1", "true", "yes")

AGENT_DIR = os.path.abspath(os.path.join(os.path.expanduser("~"), "local-agent"))
TMP_DIR = os.path.join(AGENT_DIR, ".tmp")
MEMORY_DIR = os.path.join(AGENT_DIR, ".memory")
MEMORY_FILE = os.path.join(MEMORY_DIR, "memory.json")
META_FILE = os.path.join(AGENT_DIR, "tools_meta.json")
REPOMAP_CACHE = os.path.join(MEMORY_DIR, "repomap.json")

HELPER_BAT = os.path.join(AGENT_DIR, "agent-helper.bat")
HELPER_PY = os.path.join(AGENT_DIR, "agent-helper.py")

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
SW_HIDE = getattr(subprocess, "SW_HIDE", 0)
STARTF_USESHOWWINDOW = getattr(subprocess, "STARTF_USESHOWWINDOW", 0)

SEARCH_REPLACE_RE = re.compile(
    r"(?:```[^\n]*\n)?(?P<path>[^\n`]+)\n<<<<<<< SEARCH\n(?P<search>.*?)\n=======\n(?P<replace>.*?)\n>>>>>>> REPLACE(?:\n```)?",
    re.DOTALL,
)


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


CORE_FILES = {
    "agent.py",
    "agent.bat",
    "ai.bat",
    "agent-helper.py",
    "agent-helper.bat",
    "tools_meta.json",
    "README.md",
}

IMPORTANT_EXTENSIONS = {".bat", ".cmd", ".ps1", ".reg", ".env", ".cfg", ".ini"}
IMPORTANT_NAMES = {
    "agent.py",
    "agent.bat",
    "ai.bat",
    "agent-helper.py",
    "agent-helper.bat",
    "tools_meta.json",
    "memory.json",
    "install.ps1",
    "uninstall.ps1",
    "readme.md",
    ".gitignore",
}

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"

RED = "\033[38;2;239;68;68m"
CRIMSON = "\033[38;2;185;28;28m"
DARK_RED = "\033[38;2;127;29;29m"
ROSE = "\033[38;2;251;113;133m"
GREEN = "\033[38;2;52;211;153m"
YELLOW = "\033[38;2;251;191;36m"
CYAN = "\033[38;2;34;211;238m"
MAGENTA = "\033[38;2;244;63;94m"
SLATE = "\033[38;2;148;163;184m"
BORDER_FG = "\033[38;2;153;27;27m"
CARD_ACCENT = "\033[38;2;220;38;38m"
WHITE = "\033[38;2;248;250;252m"
CODE_FG = "\033[38;2;254;202;202m"
CODE_BG = "\033[48;2;36;12;16m"
PANEL_BG = "\033[48;2;22;9;12m"
BAR_FILL_1 = "\033[38;2;127;29;29m"
BAR_FILL_2 = "\033[38;2;185;28;28m"
BAR_FILL_3 = "\033[38;2;239;68;68m"
BAR_EMPTY = "\033[38;2;58;20;24m"

NUM_CTX = 8192
NUM_PREDICT = 2048
OLLAMA_KEEP_ALIVE = "10m"
OLLAMA_CALL_TIMEOUT_SEC = 180.0
MODEL_WARMUP_TIMEOUT_SEC = 60.0
MAX_AGENT_STEPS = 16
DEFAULT_CMD_TIMEOUT_SEC = 30
DEFAULT_INSTALL_TIMEOUT_SEC = 120
STALL_WARN_SEC = 35.0
MAX_FILE_READ_CHARS = 32000
MAX_COMMAND_OUTPUT_CHARS = 3200
MAX_SEARCH_FILE_BYTES = 300_000
MAX_SEARCH_MATCHES = 40
MAX_CONTEXT_MESSAGES = 16
MAX_LESSONS = 80
HELPER_TIMEOUT_SEC = 180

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

INSTALL_KEYWORDS = (
    "winget", "choco", "scoop", "pip install", "pip3 install", "npm install",
    "docker compose", "docker pull", "msiexec", "install", "download",
    "curl", "tar ", "enable-windowsoptionalfeature", "wsl",
)

SYSTEM_PATH_MARKERS = (
    "c:\\windows", "c:/windows", "\\system32", "\\syswow64", "\\program files",
    "\\programdata", "hklm:", "reg add", "reg delete", "sc config", "sc stop",
    "sc delete", "bcdedit", "diskpart", "takeown", "icacls",
)

BLOCKED_SUBSTRINGS = (
    "shutdown", "restart-computer", "stop-computer", "wsl --shutdown",
    "bcdedit", "diskpart", "reg delete", "docker system prune", "docker volume prune",
)

HARD_BLOCKED_COMMANDS = (
    "format ", "del /s /q c:\\", "rd /s /q c:\\", "rmdir /s /q c:\\",
)

CODING_KEYWORDS = (
    "code", "script", "python", "javascript", "typescript", "powershell",
    "bash", "batch", "function", "class ", "bug", "fix", "debug", "error",
    "traceback", "exception", "compile", "syntax", "refactor", "patch",
    "api", "sql", "html", "css", "json", "yaml", "docker", "regex", "git",
    ".py", ".js", ".ts", ".ps1", ".bat", ".sh", ".cpp", ".cs", ".go", ".rs",
    "kood", "skript", "paranda", "viga", "funktsioon", "kirjuta", "loo",
)

ACTIVE_TOOL_TAG = ""
ACTIVE_STEP_TAG = ""
ACTIVE_ACTIVITY_LABEL = "Working..."
TASK_PLAN: list[dict[str, str]] = []
EDITABLE_FILES: set[str] = set()
READONLY_FILES: set[str] = set()
LAST_EDITED_FILES: list[str] = []


def now_clock() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def now_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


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
            suffix = f"({', '.join(methods[:6])})" if methods else ""
            syms.append(f"class {node.name}{suffix}")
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
            ext = os.path.splitext(fn)[1].lower()
            if ext in SKIP_EXTENSIONS:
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

    cached_entries: dict[str, Any] = cache.get("entries") if isinstance(cache.get("entries"), dict) else {}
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
        if syms:
            lines.append(f"- {rel}: " + ", ".join(syms[:8]))
        else:
            lines.append(f"- {rel}")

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
        lessons = data.get("lessons") if isinstance(data.get("lessons"), list) else []
        notes = data.get("notes") if isinstance(data.get("notes"), list) else []
        return {"lessons": lessons[-MAX_LESSONS:], "notes": notes[-30:]}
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
    mem["lessons"].append({
        "key": key,
        "kind": kind,
        "summary": cleaned[:260],
        "count": 1,
        "updated_at": now_iso(),
    })
    save_memory(mem)


def consolidate_memory() -> tuple[int, int]:
    mem = load_memory()
    raw_lessons = [x for x in (mem.get("lessons") or []) if isinstance(x, dict)]
    before_cnt = len(raw_lessons)
    merged: dict[str, dict[str, Any]] = {}
    for item in raw_lessons:
        summary = " ".join(str(item.get("summary") or "").strip().split())
        if not summary:
            continue
        key = str(item.get("key") or re.sub(r"\d+", "#", summary.lower())[:140])
        if key not in merged:
            merged[key] = {
                "key": key,
                "kind": str(item.get("kind") or "lesson"),
                "summary": summary[:260],
                "count": int(item.get("count") or 1),
                "updated_at": str(item.get("updated_at") or now_iso()),
            }
        else:
            merged[key]["count"] = int(merged[key].get("count") or 1) + int(item.get("count") or 1)
            if str(item.get("updated_at") or "") >= str(merged[key].get("updated_at") or ""):
                merged[key]["updated_at"] = str(item.get("updated_at") or now_iso())
                merged[key]["summary"] = summary[:260]
    consolidated = sorted(
        merged.values(),
        key=lambda x: (int(x.get("count") or 1), str(x.get("updated_at") or "")),
    )[-MAX_LESSONS:]
    mem["lessons"] = consolidated
    save_memory(mem)
    return before_cnt, len(consolidated)


def _relevant_lessons_block(user_prompt: str) -> str:
    mem = load_memory()
    lessons = mem.get("lessons") or []
    if not lessons:
        return ""
    tokens = {t for t in re.findall(r"[a-zA-Z0-9_]{3,}", (user_prompt or "").lower())}
    scored: list[tuple[int, str]] = []
    for item in lessons:
        if not isinstance(item, dict):
            continue
        txt = str(item.get("summary") or "").strip()
        if not txt:
            continue
        low = txt.lower()
        overlap = sum(1 for tok in tokens if tok in low)
        freq = int(item.get("count") or 1)
        scored.append((overlap * 10 + min(freq, 5), txt))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    top = [txt for _, txt in scored[:4]]
    if not top:
        top = [str(item.get("summary")) for item in lessons[-3:] if isinstance(item, dict) and item.get("summary")]
    if not top:
        return ""
    return "PERSISTENT LESSONS:\n" + "\n".join(f"- {t}" for t in top)


def _context_files_block() -> str:
    parts: list[str] = []
    for tag, files in (("EDITABLE", sorted(EDITABLE_FILES)), ("READONLY", sorted(READONLY_FILES))):
        for rel in files:
            try:
                target = safe_resolve(rel)
                if os.path.isfile(target):
                    with open(target, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read()[:8000]
                    parts.append(f"--- {tag}: {rel} ---\n{content}")
            except Exception:
                continue
    return "\n\n".join(parts)


def is_coding_task(text: str) -> bool:
    low = (text or "").lower()
    if "```" in low or "<<<<<<< SEARCH" in text:
        return True
    return any(kw in low for kw in CODING_KEYWORDS)


def select_model_for_prompt(user_text: str, current_model: str) -> str:
    if not AUTO_ROUTE:
        return current_model
    if is_coding_task(user_text):
        return CODER_MODEL
    return PRIMARY_MODEL


def ui_width(max_w: int = 124, min_w: int = 64) -> int:
    try:
        cols = shutil.get_terminal_size((120, 36)).columns
    except Exception:
        cols = 120
    return max(min_w, min(cols - 2, max_w))


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text or "")


def vis_len(text: str) -> int:
    return len(strip_ansi(text))


def format_bytes(num_bytes: int) -> str:
    val = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            return f"{int(val)}B" if unit == "B" else f"{val:.1f}{unit}"
        val /= 1024.0
    return f"{int(val)}B"


def format_duration(seconds: float) -> str:
    sec = max(0.0, float(seconds))
    if sec < 60.0:
        return f"{sec:.1f}s"
    mins, rem = divmod(int(sec), 60)
    return f"{mins:02d}:{rem:02d}"


def _build_double_rule(inner_w: int, left_ch: str, right_ch: str) -> str:
    return f"{BORDER_FG}{left_ch}{'═' * max(8, inner_w)}{right_ch}{RESET}"


def _find_ollama_executable() -> str:
    found = shutil.which("ollama") or shutil.which("ollama.exe")
    if found:
        return found
    if os.name == "nt":
        for cand in (
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Ollama", "ollama.exe"),
        ):
            if cand and os.path.isfile(cand):
                return cand
    return "ollama"


def _parse_ollama_host() -> tuple[str, int]:
    raw_host = (os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434").strip()
    cleaned = re.sub(r"^https?://", "", raw_host).split("/")[0]
    if ":" in cleaned:
        host_part, port_part = cleaned.rsplit(":", 1)
        host = host_part.strip("[]") or "127.0.0.1"
        if host in ("0.0.0.0", "::"):
            host = "127.0.0.1"
        try:
            return host, int(port_part)
        except ValueError:
            return host, 11434
    return (cleaned or "127.0.0.1"), 11434


def _wait_for_ollama_ready(max_wait_sec: float = 12.0) -> bool:
    host, port = _parse_ollama_host()
    deadline = time.monotonic() + max(1.0, max_wait_sec)
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.6):
                return True
        except OSError:
            time.sleep(0.35)
    return False


def wait_for_model_ready(model_name: str, timeout_sec: float = MODEL_WARMUP_TIMEOUT_SEC, silent: bool = False) -> tuple[bool, str]:
    if not model_name:
        return False, "no model specified"
    spinner = None if silent else ThinkingSpinner("Warming model...")
    if spinner is not None:
        spinner.start_ui()
    start_t = time.monotonic()
    result_holder: dict[str, Any] = {"ok": False, "err": ""}

    def _probe() -> None:
        try:
            kwargs: dict[str, Any] = {
                "model": model_name,
                "messages": [{"role": "user", "content": "ping"}],
                "keep_alive": OLLAMA_KEEP_ALIVE,
                "options": {"num_ctx": NUM_CTX, "num_predict": 4, "temperature": 0.0, "repeat_penalty": 1.05},
                "think": False,
            }
            if "timeout" in chat.__code__.co_varnames:
                kwargs["timeout"] = timeout_sec
            chat(**kwargs)
            result_holder["ok"] = True
        except Exception as exc:
            result_holder["err"] = str(exc).strip()

    t = threading.Thread(target=_probe, daemon=True)
    t.start()
    t.join(timeout=max(2.0, timeout_sec))
    if spinner is not None:
        spinner.stop_ui()

    elapsed = time.monotonic() - start_t
    if t.is_alive():
        msg = f"model '{model_name}' still loading after {elapsed:.1f}s"
        if not silent:
            ui_badge("MODEL WAIT", YELLOW, msg)
        return False, msg
    if result_holder["ok"]:
        msg = f"agent ready · model '{model_name}' loaded in {elapsed:.1f}s"
        if not silent:
            ui_badge("AGENT READY", GREEN, msg)
        return True, msg
    err_short = (result_holder["err"] or "unknown error").splitlines()[0][:140]
    msg = f"model '{model_name}' failed after {elapsed:.1f}s: {err_short}"
    if not silent:
        ui_badge("MODEL ERR", RED, msg)
    return False, msg


def restart_ollama_service(silent: bool = False, warm_model: Optional[str] = None) -> tuple[bool, str]:
    ollama_exe = _find_ollama_executable()
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/IM", "ollama.exe"], capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW, startupinfo=_hidden_startupinfo())
            time.sleep(1.0)
            flags = (DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | NO_WINDOW) if (DETACHED_PROCESS or CREATE_NEW_PROCESS_GROUP or NO_WINDOW) else 0
            subprocess.Popen([ollama_exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags, startupinfo=_hidden_startupinfo())
        else:
            subprocess.run(["pkill", "-f", "ollama"], capture_output=True, text=True, timeout=8)
            time.sleep(1.0)
            subprocess.Popen([ollama_exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        if not _wait_for_ollama_ready(max_wait_sec=12.0):
            return True, "ollama serve started, port still warming up"
        if not silent:
            ui_badge("OLLAMA", GREEN, "ollama restarted and ready")
        if warm_model:
            return wait_for_model_ready(warm_model, timeout_sec=MODEL_WARMUP_TIMEOUT_SEC, silent=silent)
        return True, "ollama restarted and ready"
    except Exception as exc:
        msg = f"ollama restart failed: {exc}"
        if not silent:
            ui_badge("OLLAMA ERR", RED, msg)
        return False, msg


def apply_config_args(raw_args: str) -> str:
    global NUM_CTX, NUM_PREDICT, OLLAMA_KEEP_ALIVE, MAX_AGENT_STEPS, DEFAULT_CMD_TIMEOUT_SEC, STALL_WARN_SEC, AUTO_COMMIT
    cleaned = (raw_args or "").strip()
    if not cleaned:
        return (
            f"Context: {NUM_CTX} · MaxOut: {NUM_PREDICT} · Keep-Alive: {OLLAMA_KEEP_ALIVE} · "
            f"StallGuard: {int(STALL_WARN_SEC)}s · Steps: {MAX_AGENT_STEPS} · CmdTimeout: {DEFAULT_CMD_TIMEOUT_SEC}s · "
            f"AutoCommit: {'ON' if AUTO_COMMIT else 'OFF'}"
        )
    pairs = re.findall(r"([a-zA-Z0-9_-]+)\s*(?:=|\s+)\s*([^\s,;]+)", cleaned)
    if not pairs:
        return "invalid syntax · use: /config maxout=2048 keep=10m steps=16 ctx=8192 timeout=30 autocommit=on"
    changes: list[str] = []
    for k_raw, v_raw in pairs:
        key = k_raw.strip().lower().replace("-", "_")
        val = v_raw.strip().lower()
        if key in ("maxout", "max_out", "predict", "num_predict") and val.isdigit():
            n = int(val)
            if 128 <= n <= 8192:
                NUM_PREDICT = n
                changes.append(f"MaxOut={n}")
        elif key in ("keep", "keep_alive", "keepalive") and val:
            OLLAMA_KEEP_ALIVE = val
            changes.append(f"Keep-Alive={val}")
        elif key in ("steps", "max_steps") and val.isdigit():
            n = int(val)
            if 1 <= n <= 50:
                MAX_AGENT_STEPS = n
                changes.append(f"Steps={n}")
        elif key in ("ctx", "context", "num_ctx") and val.isdigit():
            n = int(val)
            if 1024 <= n <= 32768:
                NUM_CTX = n
                changes.append(f"Context={n}")
        elif key in ("timeout", "cmd_timeout"):
            raw_n = val.rstrip("s")
            if raw_n.isdigit() and 5 <= int(raw_n) <= 300:
                DEFAULT_CMD_TIMEOUT_SEC = int(raw_n)
                changes.append(f"CmdTimeout={DEFAULT_CMD_TIMEOUT_SEC}s")
        elif key in ("autocommit", "auto_commit") and val in ("on", "off", "1", "0", "true", "false"):
            AUTO_COMMIT = val in ("on", "1", "true")
            changes.append(f"AutoCommit={'ON' if AUTO_COMMIT else 'OFF'}")
    return "updated: " + ", ".join(changes) if changes else "no valid keys changed"


def _run_git(args: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=AGENT_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            creationflags=NO_WINDOW,
            startupinfo=_hidden_startupinfo(),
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
    code, status_out = _run_git(["status", "--porcelain"])
    if code != 0 or not status_out.strip():
        return "no changes"
    _run_git(["add", "-A"])
    msg = f"agent(v2): {(reason or 'edit').strip()[:64]}"
    c_code, c_out = _run_git(["commit", "-m", msg])
    if c_code == 0:
        ui_badge("GIT COMMIT", GREEN, msg)
        return f"committed: {msg}"
    return c_out


def apply_search_replace_blocks(text: str) -> dict[str, Any]:
    applied: list[str] = []
    failed: list[str] = []
    for m in SEARCH_REPLACE_RE.finditer(text or ""):
        rel = m.group("path").strip().strip("`")
        search = m.group("search")
        replace = m.group("replace")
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
        newline_mode = "\r\n" if target.lower().endswith(".bat") else "\n"
        _write_file_utf8_nobom(target, updated, newline_mode=newline_mode)
        applied.append(rel)
        if rel not in LAST_EDITED_FILES:
            LAST_EDITED_FILES.append(rel)
        ui_badge("S/R PATCH", GREEN, rel)
        if target.lower().endswith(".py"):
            verify_python_script(target)
    if applied:
        auto_commit_edits(", ".join(applied))
    return {"applied": applied, "failed": failed}


def render_help_card() -> None:
    lines = [
        f"## {VERSION} Commands (/help)",
        "- `/add <file>` / `/read <file>` / `/drop <file>` / `/files` — Manage editable & read-only context.",
        "- `/map` — Refresh & display AST/symbol repository map.",
        "- `/apply` — Apply `SEARCH/REPLACE` blocks from the last assistant message.",
        "- `/diff` / `/commit [msg]` / `/undo` / `/autocommit` — Git workflow controls.",
        "- `/test` — Run syntax + pytest/unittest verification.",
        "- `/auto` `/coder` `/uncensored` `/heavy` `/model <name>` — Model routing.",
        "- `/prompt` `/config` `/restart` `/tree` `/memory` `/compact` `/clear` `/exit`.",
    ]
    render_response_card(f"{VERSION} // /help", "\n".join(lines))


def render_help_plus_card(active_model: str) -> None:
    lines = [
        f"## {VERSION} Full Agent Capabilities (/help+)",
        f"- **Models:** Primary `{PRIMARY_MODEL}`, Coder `{CODER_MODEL}`, Fallback `{FALLBACK_MODEL}`, Heavy `{HEAVY_MODEL}`, Active `{active_model}`.",
        f"- **Aider-style features:** Cached Repo Map, `SEARCH/REPLACE` multi-file patcher, EDIT/READ context, Git auto-commit & undo, test loop.",
        f"- **Workspace:** `{AGENT_DIR}` · **AutoCommit:** `{'ON' if AUTO_COMMIT else 'OFF'}`.",
    ]
    render_response_card(f"{VERSION} // /help+", "\n".join(lines))


def _prompt_via_notepad(initial_text: str = "") -> Optional[str]:
    ensure_workspace()
    tmp_path = os.path.join(TMP_DIR, "prompt_input.txt")
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(initial_text)
        subprocess.run(["notepad.exe", tmp_path], check=False)
        with open(tmp_path, "r", encoding="utf-8") as f:
            return f.read().strip() or None
    except Exception:
        return None
    finally:
        try:
            if os.path.isfile(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


def open_prompt_window(title: str = f"{VERSION} // /PROMPT", initial_text: str = "") -> Optional[str]:
    if tk is None:
        return _prompt_via_notepad(initial_text)
    submitted: dict[str, Any] = {"text": None}
    try:
        root = tk.Tk()
    except Exception:
        return _prompt_via_notepad(initial_text)

    root.title(title)
    root.geometry("760x480")
    root.configure(bg="#09090B")
    root.attributes("-topmost", True)

    header = tk.Frame(root, bg="#141418", padx=12, pady=8)
    header.pack(fill="x")
    tk.Label(
        header,
        text="MULTILINE PROMPT INPUT · Ctrl+Enter to send",
        bg="#141418",
        fg="#EF4444",
        font=("Consolas", 9, "bold"),
    ).pack(side="left")

    editor_frame = tk.Frame(root, bg="#141418", highlightbackground="#27272A", highlightthickness=1)
    editor_frame.pack(fill="both", expand=True, padx=12, pady=(8, 10))
    text_box = tk.Text(
        editor_frame,
        bg="#09090B",
        fg="#F8FAFC",
        insertbackground="#EF4444",
        font=("Consolas", 10),
        wrap="word",
        undo=True,
        relief="flat",
        padx=10,
        pady=10,
    )
    text_box.pack(fill="both", expand=True)
    if initial_text:
        text_box.insert("1.0", initial_text)

    def _send(_event=None) -> str:
        val = text_box.get("1.0", "end-1c").strip()
        submitted["text"] = val or None
        root.destroy()
        return "break"

    def _cancel(_event=None) -> str:
        root.destroy()
        return "break"

    text_box.bind("<Control-Return>", _send)
    text_box.bind("<Escape>", _cancel)

    footer = tk.Frame(root, bg="#09090B", padx=12)
    footer.pack(fill="x", pady=(0, 10))
    tk.Button(footer, text="Cancel (Esc)", command=_cancel, bg="#18181B", fg="#E4E4E7", relief="flat", padx=14, pady=6).pack(side="right", padx=(8, 0))
    tk.Button(footer, text="Send (Ctrl+Enter)", command=_send, bg="#EF4444", fg="#FFFFFF", relief="flat", padx=16, pady=6).pack(side="right")

    text_box.focus_set()
    root.mainloop()
    return submitted["text"]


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
    def __init__(
        self,
        label: Optional[str] = None,
        on_stall: Optional[Callable[[float], None]] = None,
        style_index: Optional[int] = None,
    ) -> None:
        self.label = (label or ACTIVE_ACTIVITY_LABEL or "Working...").strip()
        self.on_stall = on_stall
        self.start = time.monotonic()
        self.stop_event = threading.Event()
        self.idx = 0 if style_index is None else (style_index % len(BUFFER_SLASH_FRAMES))
        self.warned_stall = False
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _render_frame(self) -> None:
        elapsed = time.monotonic() - self.start
        step_part = f"{_format_step_tag(ACTIVE_STEP_TAG)} " if ACTIVE_STEP_TAG else ""
        if elapsed >= STALL_WARN_SEC:
            stall_part = f" {YELLOW}{BOLD}[SLOW/STALL? {elapsed:.0f}s]{RESET}"
            if not self.warned_stall:
                self.warned_stall = True
                if self.on_stall:
                    try:
                        self.on_stall(elapsed)
                    except Exception:
                        pass
        else:
            stall_part = f" {DIM}{SLATE}({elapsed:.1f}s){RESET}"
        sys.stdout.write(
            f"\r\033[2K  {CARD_ACCENT}│{RESET} {_format_rose_buffer_anim(self.idx, 6)} "
            f"{step_part}{WHITE}{self.label}{RESET}{stall_part}"
        )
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
        elapsed = time.monotonic() - self.start
        self.stop_event.set()
        self.thread.join(timeout=1.0)
        sys.stdout.write("\r\033[2K")
        sys.stdout.flush()
        if elapsed >= STALL_WARN_SEC:
            ui_badge("STALL ALERT", YELLOW, f"{self.label} took {elapsed:.1f}s")


def build_system_prompt(model_name: str, user_prompt: str = "") -> str:
    lessons_txt = _relevant_lessons_block(user_prompt)
    lessons_section = f"\n\n{lessons_txt}" if lessons_txt else ""
    rmap = build_repo_map(max_files=80)
    ctx_files = _context_files_block()
    ctx_section = f"\n\n{ctx_files}" if ctx_files else ""
    return f"""You are {VERSION}, an aider-capable autonomous local coding & system execution agent running on {model_name}.
Workspace: {AGENT_DIR}

{rmap}{ctx_section}

EDITING PROTOCOL:
1. Prefer `patch_file` or `apply_search_replace` (`<<<<<<< SEARCH` / `=======` / `>>>>>>> REPLACE`) for surgical edits.
2. Use `write_file` for new files or full rewrites.
3. Verify Python edits with `run_tests` or `run_smoke_check`.
4. Be direct and complete.{lessons_section}"""


def _normalize_tool_args(fn_name: str, fn_args: Any) -> dict[str, Any]:
    args: dict[str, Any] = dict(fn_args) if isinstance(fn_args, dict) else {}
    if fn_name in ("write_file", "patch_file", "read_file", "delete_file") and not str(args.get("filename") or "").strip():
        for alt in ("path", "file_path", "filepath", "file", "target"):
            if isinstance(args.get(alt), str) and args[alt].strip():
                args["filename"] = args[alt].strip()
                break
    if fn_name == "write_file" and args.get("content") is None:
        for alt in ("text", "code", "body", "file_content"):
            if alt in args and args[alt] is not None:
                args["content"] = str(args[alt])
                break
    return args


def _extract_inline_tool_calls(content: str) -> tuple[list[Any], str]:
    raw = (content or "").strip()
    if not raw:
        return [], content
    cleaned = re.sub(r"```[a-zA-Z0-9_-]*\s*", "", raw).replace("```", "")
    decoder = json.JSONDecoder()
    recovered: list[Any] = []
    spans: list[tuple[int, int]] = []
    idx = 0
    while idx < len(cleaned):
        brace = cleaned.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end_idx = decoder.raw_decode(cleaned[brace:])
        except Exception:
            idx = brace + 1
            continue
        if isinstance(obj, dict):
            fn_name = obj.get("name") or obj.get("tool") or obj.get("function")
            fn_args = obj.get("arguments")
            if isinstance(fn_name, str) and fn_name.strip() in TOOL_MAP:
                if isinstance(fn_args, str):
                    try:
                        fn_args = json.loads(fn_args)
                    except Exception:
                        fn_args = {}
                recovered.append(
                    SimpleNamespace(
                        function=SimpleNamespace(
                            name=fn_name.strip(),
                            arguments=_normalize_tool_args(fn_name.strip(), fn_args),
                        )
                    )
                )
                spans.append((brace, brace + end_idx))
        idx = max(brace + 1, brace + end_idx)
    if not recovered:
        return [], content
    leftover = cleaned
    for s, e in reversed(spans):
        leftover = leftover[:s] + leftover[e:]
    return recovered, re.sub(r"\n{3,}", "\n\n", leftover).strip()


def _normalize_command(command: str) -> str:
    cmd = (command or "").strip()
    m = re.search(r"^(.*?)\|\s*head\s+-n?\s*(\d+)\s*$", cmd, flags=re.IGNORECASE)
    if m:
        return (
            f'powershell -NoProfile -WindowStyle Hidden -Command '
            f'"({m.group(1).strip()}) | Select-Object -First {max(1, min(int(m.group(2)), 500))}"'
        )
    return cmd


def _compact_command_output(text: str, max_chars: int = MAX_COMMAND_OUTPUT_CHARS) -> str:
    raw = (text or "").strip()
    if len(raw) <= max_chars:
        return raw
    head_len = max(500, int(max_chars * 0.3))
    tail_len = max(900, max_chars - head_len - 80)
    return f"{raw[:head_len]}\n\n... [truncated {len(raw) - head_len - tail_len} chars] ...\n\n{raw[-tail_len:]}"


def _prune_messages(messages: list[dict[str, Any]], max_msgs: int = MAX_CONTEXT_MESSAGES) -> list[dict[str, Any]]:
    if len(messages) <= max_msgs:
        return messages
    sys_msg = messages[0]
    tail = [dict(m) if isinstance(m, dict) else m for m in messages[-(max_msgs - 1) :]]
    for item in tail[:-4]:
        if isinstance(item, dict) and item.get("role") == "tool":
            c = str(item.get("content") or "")
            if len(c) > 650:
                item["content"] = c[:300] + "\n... [compacted] ...\n" + c[-250:]
    return [sys_msg, *tail]


def is_refusal(text: str) -> bool:
    low = (text or "").strip().lower()
    return bool(low) and any(re.search(pat, low) for pat in REFUSAL_PATTERNS)


def enable_vt() -> None:
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.GetStdHandle(-11)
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


def _fit_row_to_inner_w(raw: str, inner_w: int) -> str:
    vis = vis_len(raw)
    if vis <= inner_w:
        return f"  {BORDER_FG}║{RESET}{raw}{' ' * (inner_w - vis)}{BORDER_FG}║{RESET}"
    trimmed = strip_ansi(raw)[: max(1, inner_w - 1)] + "…"
    return f"  {BORDER_FG}║{RESET}{CODE_FG}{trimmed}{RESET}{BORDER_FG}║{RESET}"


def render_startup_banner(active_model: str, status_tag: str = "READY") -> None:
    w = ui_width(max_w=124, min_w=78)
    inner_w = w - 4

    top_border = f"  {_build_double_rule(inner_w, '╔', '╗')}"
    mid_border = f"  {_build_double_rule(inner_w, '╠', '╣')}"
    sub_border = f"  {BORDER_FG}╟{'─' * inner_w}╢{RESET}"
    bot_border = f"  {_build_double_rule(inner_w, '╚', '╝')}"

    title_line = f"  {RED}{BOLD}{APP_NAME}{RESET}  {ROSE}{BOLD}{VERSION_LABEL}{RESET}  {DIM}{SLATE}· Aider-Mode CLI Agent{RESET}"
    line_1 = (
        f"  {SLATE}Status:{RESET} {ROSE}{BOLD}{status_tag}{RESET}"
        f"  {BORDER_FG}│{RESET}  {SLATE}Primary:{RESET} {WHITE}{BOLD}{PRIMARY_MODEL}{RESET}"
        f"  {BORDER_FG}│{RESET}  {SLATE}Coder:{RESET} {CYAN}{CODER_MODEL}{RESET}"
        f"  {BORDER_FG}│{RESET}  {SLATE}AutoCommit:{RESET} {GREEN if AUTO_COMMIT else YELLOW}{'ON' if AUTO_COMMIT else 'OFF'}{RESET}"
    )
    line_2 = (
        f"  {SLATE}Active:{RESET} {WHITE}{BOLD}{active_model}{RESET}"
        f"  {BORDER_FG}│{RESET}  {SLATE}AutoRoute:{RESET} {GREEN if AUTO_ROUTE else YELLOW}{'ON' if AUTO_ROUTE else 'OFF'}{RESET}"
        f"  {BORDER_FG}│{RESET}  {SLATE}Workspace:{RESET} {CODE_FG}{AGENT_DIR}{RESET}"
    )
    line_3 = (
        f"  {DIM}{SLATE}/add /read /drop /map /apply /diff /commit /undo /test /auto /coder /config /clear /exit{RESET}"
    )

    rows = [
        "",
        top_border,
        _fit_row_to_inner_w("", inner_w),
        _fit_row_to_inner_w(title_line, inner_w),
        _fit_row_to_inner_w("", inner_w),
        mid_border,
        _fit_row_to_inner_w(line_1, inner_w),
        _fit_row_to_inner_w(line_2, inner_w),
        sub_border,
        _fit_row_to_inner_w(line_3, inner_w),
        bot_border,
        "",
    ]
    print("\n".join(rows), flush=True)


def ui_badge(tag: str, color: str, detail: str = "") -> None:
    ts = now_clock()
    w = ui_width()
    step_part = f"{_format_step_tag(ACTIVE_STEP_TAG)} " if ACTIVE_STEP_TAG else ""
    tool_tag = f"{ROSE}[{ACTIVE_TOOL_TAG}]{RESET} " if ACTIVE_TOOL_TAG else ""
    left = f"  {CARD_ACCENT}│{RESET} {CARD_ACCENT}{BOLD}[{tag:<11}]{RESET} {DIM}{SLATE}{ts}{RESET} {step_part}{tool_tag}"
    if detail:
        max_det = max(18, w - vis_len(left) - 2)
        trimmed = detail if len(detail) <= max_det else detail[: max_det - 1] + "…"
        print(f"{left}{color}{trimmed}{RESET}", flush=True)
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
    inner_w = max(56, w - 4)
    ts = now_clock()
    top_rule = f"  {_build_double_rule(inner_w, '╔', '╗')}"
    mid_rule = f"  {_build_double_rule(inner_w, '╠', '╣')}"
    bot_rule = f"  {_build_double_rule(inner_w, '╚', '╝')}"
    hdr_left = f"  {RED}{BOLD}{VERSION}{RESET} {CRIMSON}//{RESET} {WHITE}{BOLD}{model_name}{RESET}"
    hdr_right = f"{GREEN}●{RESET} {DIM}{SLATE}{ts}{RESET}  "
    gap = max(1, inner_w - vis_len(hdr_left) - vis_len(hdr_right))
    hdr_line = f"  {BORDER_FG}║{RESET}{hdr_left}{' ' * gap}{hdr_right}{BORDER_FG}║{RESET}"
    print(f"\n{top_rule}\n{hdr_line}\n{mid_rule}", flush=True)

    in_code = False
    text_width = max(36, inner_w - 4)

    def _emit(styled_inner: str) -> None:
        pad = max(0, inner_w - 2 - vis_len(styled_inner))
        print(f"  {BORDER_FG}║{RESET} {styled_inner}{' ' * pad} {BORDER_FG}║{RESET}", flush=True)

    _emit("")
    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            _emit(
                f"{PANEL_BG}{ROSE}{BOLD} ▸ {(stripped[3:].strip() or 'code').lower()} {RESET}"
                if in_code
                else f"{DIM}{BORDER_FG}{'─' * min(32, text_width - 2)}{RESET}"
            )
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
        hm = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if hm:
            for wl in wrap_plain_line(
                format_inline_markdown(hm.group(2).strip()),
                text_width,
                indent=f"{RED}{BOLD}▸ ",
                subsequent_indent="  ",
            ):
                _emit(f"{wl}{RESET}")
            continue
        bm = re.match(r"^(\s*)[*\-•]\s+(.*)$", raw_line)
        if bm:
            indent_spaces = "  " * (len(bm.group(1)) // 2)
            for wl in wrap_plain_line(
                format_inline_markdown(bm.group(2).strip()),
                text_width,
                indent=f"{indent_spaces}{RED}•{RESET} ",
                subsequent_indent=f"{indent_spaces}  ",
            ):
                _emit(wl)
            continue
        for wl in wrap_plain_line(format_inline_markdown(stripped), text_width):
            _emit(wl)
    _emit("")
    print(f"{bot_rule}\n", flush=True)


def _colorize_red_bar(filled_len: int, bar_len: int) -> str:
    parts = []
    for i in range(bar_len):
        if i < filled_len:
            ratio = (i + 1) / max(1, filled_len)
            col = BAR_FILL_1 if ratio < 0.45 else (BAR_FILL_2 if ratio < 0.82 else BAR_FILL_3)
            parts.append(f"{col}█{RESET}")
        else:
            parts.append(f"{BAR_EMPTY}░{RESET}")
    return "".join(parts)


class LiveProgressUI:
    def __init__(self, label: str, is_install: bool, timeout_sec: int, tool_tag: str = "") -> None:
        self.label = label
        self.is_install = is_install
        self.timeout_sec = max(1, timeout_sec)
        self.tool_tag = tool_tag
        self.start = time.monotonic()
        self.last_output_at = self.start
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.last_line = ""
        self.line_count = 0
        self.byte_count = 0
        self.explicit_pct: float | None = None
        self.phase = "SYNC" if is_install else "RUN"
        self.rendered_line_count = 0
        self.spin_idx = 0
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def push_line(self, line: str) -> None:
        raw_len = len(line.encode("utf-8", errors="replace"))
        clean = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", line).strip()
        if not clean:
            return
        with self.lock:
            self.last_output_at = time.monotonic()
            self.line_count += 1
            self.byte_count += raw_len
            self.last_line = clean
            pct_matches = re.findall(r"(?<!\w)(\d{1,3}(?:\.\d+)?)\s*%", clean)
            if pct_matches:
                try:
                    val = float(pct_matches[-1])
                    if 0.0 <= val <= 100.0:
                        self.explicit_pct = val
                except ValueError:
                    pass

    def _compute_ratio(self, elapsed: float) -> float:
        if self.explicit_pct is not None:
            return max(0.02, min(0.99, self.explicit_pct / 100.0))
        return min(0.92, (elapsed / max(4.0, min(self.timeout_sec * 0.75, 45.0))) * 0.85 + 0.05)

    def _build_block(self, final: bool = False, ok: bool = True) -> list[str]:
        w = ui_width()
        inner_w = max(56, w - 4)
        now = time.monotonic()
        elapsed = now - self.start
        idle_sec = int(now - self.last_output_at)
        with self.lock:
            last_ln = self.last_line
            phase_snap = "OK" if (final and ok) else ("ERR" if final else self.phase)
            ratio = 1.0 if (final and ok) else self._compute_ratio(elapsed)
            l_cnt, b_cnt = self.line_count, self.byte_count
        pct_int = int(round(ratio * 100))
        bar = _colorize_red_bar(max(0, min(20, int(round(20 * ratio)))), 20)
        pulse = f"{GREEN}{BOLD}[✓]{RESET}" if (final and ok) else (f"{RED}{BOLD}[✕]{RESET}" if final else _format_rose_buffer_anim(self.spin_idx, 5))
        row1 = (
            f" {pulse} {RED}{BOLD}{phase_snap:<7}{RESET} [{bar}] {WHITE}{BOLD}{pct_int:>3}%{RESET} "
            f"{DIM}{SLATE}{format_duration(elapsed)} · {l_cnt}L · {format_bytes(b_cnt)} · idle {idle_sec}s{RESET}"
        )
        clipped = last_ln if len(last_ln) <= max(24, inner_w - 4) else "…" + last_ln[-(max(24, inner_w - 5)) :]
        row2 = f" {DIM}{CODE_FG}{clipped}{RESET}" if last_ln else f" {DIM}{SLATE}waiting…{RESET}"
        return [
            f"  {BORDER_FG}┌{'─' * inner_w}┐{RESET}",
            f"  {BORDER_FG}│{RESET}{row1}{' ' * max(0, inner_w - vis_len(row1))}{BORDER_FG}│{RESET}",
            f"  {BORDER_FG}│{RESET}{row2}{' ' * max(0, inner_w - vis_len(row2))}{BORDER_FG}│{RESET}",
            f"  {BORDER_FG}└{'─' * inner_w}┘{RESET}",
        ]

    def _draw(self, final: bool = False, ok: bool = True) -> None:
        block = self._build_block(final=final, ok=ok)
        prefix = f"\033[{self.rendered_line_count}F" if self.rendered_line_count > 0 else ""
        self.rendered_line_count = len(block)
        sys.stdout.write(prefix + "".join(f"\033[2K{r}\n" for r in block))
        sys.stdout.flush()

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            with self.lock:
                self._draw(False)
                self.spin_idx += 1
            time.sleep(0.16)

    def start_ui(self) -> None:
        with self.lock:
            self._draw(False)
        self.thread.start()

    def finish_ui(self, ok: bool) -> None:
        self.stop_event.set()
        self.thread.join(timeout=1.0)
        with self.lock:
            self._draw(True, ok=ok)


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


def _is_important_file(target_path: str) -> bool:
    name_low = os.path.basename(target_path).lower()
    ext_low = os.path.splitext(name_low)[1].lower()
    if name_low in IMPORTANT_NAMES or name_low in {f.lower() for f in CORE_FILES}:
        return True
    if ext_low in IMPORTANT_EXTENSIONS:
        return True
    if f"{os.sep}.memory{os.sep}" in target_path.lower() or f"{os.sep}.git{os.sep}" in target_path.lower():
        return True
    return False


def _confirm_important_file(action: str, rel_path: str) -> bool:
    ui_badge("CONFIRM", YELLOW, f"{action} important file: {rel_path}")
    while True:
        try:
            ans = input(
                f"  {CARD_ACCENT}│{RESET} {YELLOW}{BOLD}Allow {action} on '{rel_path}'? [y/n]: {RESET}"
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        if ans in ("y", "yes"):
            return True
        if ans in ("n", "no"):
            return False


def update_tool_meta(cmd_name: str, summary: str) -> None:
    ensure_workspace()
    data: dict[str, str] = {}
    if os.path.exists(META_FILE):
        try:
            with open(META_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        except Exception:
            data = {}
    data[cmd_name.lower()] = summary.strip() or f"Local CLI tool ({cmd_name}.py)"
    with open(META_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _find_notepad_plus_plus() -> Optional[str]:
    found = shutil.which("notepad++") or shutil.which("notepad++.exe")
    if found and os.path.isfile(found):
        return found
    if os.name == "nt":
        for cand in (
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Notepad++", "notepad++.exe"),
            os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Notepad++", "notepad++.exe"),
            os.path.join(os.environ.get("LocalAppData", ""), "Notepad++", "notepad++.exe"),
        ):
            if cand and os.path.isfile(cand):
                return cand
    return None


def _write_file_utf8_nobom(target: str, normalized_content: str, newline_mode: str = "\n") -> tuple[bool, str]:
    os.makedirs(os.path.dirname(target), exist_ok=True)
    text_to_write = normalized_content.replace("\r\n", "\n")
    if newline_mode == "\r\n":
        text_to_write = text_to_write.replace("\n", "\r\n")
    with open(target, "w", encoding="utf-8", newline="") as f:
        f.write(text_to_write)
    if OPEN_IN_EDITOR and os.name == "nt":
        npp = _find_notepad_plus_plus()
        if npp:
            subprocess.Popen([npp, target], close_fds=True)
    return True, "written (UTF-8)"


def verify_python_script(target: str) -> tuple[bool, str]:
    chk = subprocess.run(
        [sys.executable, "-m", "py_compile", target],
        cwd=AGENT_DIR,
        capture_output=True,
        text=True,
        timeout=10,
        creationflags=NO_WINDOW,
        startupinfo=_hidden_startupinfo(),
    )
    if chk.returncode != 0:
        err = (chk.stderr or chk.stdout or "").strip()
        ui_badge("COMPILE ERR", RED, err)
        record_lesson("compile_error", f"{os.path.basename(target)} py_compile error: {err[:160]}")
        return False, f"py_compile failed:\n{err}"
    ui_badge("COMPILE OK", GREEN, os.path.basename(target))
    return True, "OK"


def _maybe_scaffold_root_cli(target: str, content: str) -> None:
    root_abs = os.path.abspath(AGENT_DIR)
    if os.path.dirname(os.path.abspath(target)).lower() != root_abs:
        return
    fname = os.path.basename(target)
    if not fname.lower().endswith(".py") or fname.lower() in {f.lower() for f in CORE_FILES}:
        return
    stem = fname[:-3]
    bat_path = os.path.join(root_abs, f"{stem}.bat")
    with open(bat_path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f'@echo off\r\n"{sys.executable}" "%~dp0{fname}" %*\r\n')
    update_tool_meta(stem, f"Local CLI tool ({fname})")


def set_plan(steps: list[dict[str, str]]) -> str:
    global TASK_PLAN
    TASK_PLAN = [
        {
            "step": str(item.get("step") or item.get("title") or f"Step {i}").strip(),
            "status": (
                str(item.get("status") or "pending").strip().lower()
                if str(item.get("status") or "pending").strip().lower() in ("pending", "in_progress", "done")
                else "pending"
            ),
        }
        for i, item in enumerate(steps or [], start=1)
        if isinstance(item, dict) and str(item.get("step") or item.get("title") or "").strip()
    ]
    done_cnt = sum(1 for s in TASK_PLAN if s["status"] == "done")
    ui_badge("PLAN", ROSE, f"{done_cnt}/{len(TASK_PLAN)} done")
    return json.dumps(TASK_PLAN, ensure_ascii=False)


def repo_map_tool(force: bool = False) -> str:
    return build_repo_map(max_files=120, force=bool(force))


def search_in_files(query: str, subdir: str = ".", extensions: Optional[list[str]] = None) -> str:
    if not query or not str(query).strip():
        return "ERROR: Empty search query."
    base_dir = AGENT_DIR if subdir in ("", ".", "./", ".\\") else safe_resolve(subdir)
    if not os.path.exists(base_dir):
        return f"NOT FOUND: {subdir}"
    allowed = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in (extensions or [])}
    q_low = str(query).lower()
    hits: list[str] = []
    for root, dirs, files in os.walk(base_dir):
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
        for fn in sorted(files):
            ext = os.path.splitext(fn)[1].lower()
            if ext in SKIP_EXTENSIONS or (allowed and ext not in allowed):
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


def read_file(filename: str) -> str:
    target = safe_resolve(filename)
    if not os.path.exists(target):
        return f"NOT FOUND: {filename}"
    if os.path.isdir(target):
        return "DIR:\n" + "\n".join(sorted(os.listdir(target))[:100])
    ext = os.path.splitext(target)[1].lower()
    if ext in SKIP_EXTENSIONS or os.path.getsize(target) > MAX_SEARCH_FILE_BYTES:
        return f"SKIPPED {filename}"
    with open(target, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return text[:MAX_FILE_READ_CHARS] + ("\n... [truncated] ..." if len(text) > MAX_FILE_READ_CHARS else "")


def patch_file(filename: str, old_text: str, new_text: str) -> str:
    target = safe_resolve(filename)
    if not os.path.isfile(target):
        return f"NOT FOUND: {filename}"
    rel = os.path.relpath(target, AGENT_DIR).replace("\\", "/")
    if _is_important_file(target) and not _confirm_important_file("patch", rel):
        return f"DENIED by user: patching {rel} was cancelled."
    with open(target, "r", encoding="utf-8", errors="replace") as f:
        original = f.read()
    count = original.count(old_text)
    if count != 1:
        return f"ERROR: Snippet matched {count} times."
    updated = original.replace(old_text, new_text, 1)
    newline_mode = "\r\n" if target.lower().endswith(".bat") else "\n"
    _write_file_utf8_nobom(target, updated, newline_mode=newline_mode)
    if rel not in LAST_EDITED_FILES:
        LAST_EDITED_FILES.append(rel)
    ui_badge("PATCH", GREEN, rel)
    if target.lower().endswith(".py"):
        ok, msg = verify_python_script(target)
        if not ok:
            return f"PATCHED {rel}, verification failed: {msg}"
        _maybe_scaffold_root_cli(target, updated)
    auto_commit_edits(f"patch {rel}")
    return f"OK: patched {rel}"


def apply_search_replace_tool(diff_text: str) -> str:
    res = apply_search_replace_blocks(diff_text)
    return json.dumps(res, ensure_ascii=False)


def write_file(filename: str, content: str) -> str:
    target = safe_resolve(filename)
    rel = os.path.relpath(target, AGENT_DIR).replace("\\", "/")
    if os.path.exists(target) and _is_important_file(target) and not _confirm_important_file("overwrite", rel):
        return f"DENIED by user: overwriting {rel} was cancelled."
    if not os.path.exists(target) and _is_important_file(target) and not _confirm_important_file("create", rel):
        return f"DENIED by user: creating {rel} was cancelled."
    newline_mode = "\r\n" if target.lower().endswith(".bat") else "\n"
    ok_w, msg_w = _write_file_utf8_nobom(target, content, newline_mode=newline_mode)
    if not ok_w:
        return f"ERROR: {msg_w}"
    if rel not in LAST_EDITED_FILES:
        LAST_EDITED_FILES.append(rel)
    ui_badge("WRITE", GREEN, rel)
    if target.lower().endswith(".py"):
        ok_v, msg_v = verify_python_script(target)
        if not ok_v:
            return f"WROTE {rel}, verification failed: {msg_v}"
        _maybe_scaffold_root_cli(target, content)
    auto_commit_edits(f"write {rel}")
    return f"OK: wrote {rel}"


def delete_file(filename: str) -> str:
    target = safe_resolve(filename)
    rel = os.path.relpath(target, AGENT_DIR).replace("\\", "/")
    if (
        os.path.dirname(os.path.abspath(target)).lower() == os.path.abspath(AGENT_DIR).lower()
        and os.path.basename(target).lower() in {f.lower() for f in CORE_FILES}
    ):
        return f"ERROR: Protected core file {rel} cannot be deleted."
    if not os.path.exists(target):
        return f"NOT FOUND: {filename}"
    if _is_important_file(target) and not _confirm_important_file("delete", rel):
        return f"DENIED by user: deleting {rel} was cancelled."
    if os.path.isdir(target):
        shutil.rmtree(target)
    else:
        os.remove(target)
    return f"OK: deleted {rel}"


def run_tests(target: str = ".") -> str:
    py_files: list[str] = []
    for root, dirs, files in os.walk(AGENT_DIR):
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
        for fn in sorted(files):
            if fn.endswith(".py"):
                py_files.append(os.path.join(root, fn))
    compile_errors: list[str] = []
    for pf in py_files[:60]:
        ok, msg = verify_python_script(pf)
        if not ok:
            compile_errors.append(msg)
    if compile_errors:
        return "FAIL (py_compile):\n" + "\n".join(compile_errors)
    res = _run_hidden_shell_command(f'"{sys.executable}" -m pytest -q', cwd=AGENT_DIR, timeout=45)
    if res.returncode == 5 or "no module named pytest" in (res.stderr or "").lower():
        res = _run_hidden_shell_command(f'"{sys.executable}" -m unittest discover -s . -q', cwd=AGENT_DIR, timeout=45)
    verdict = "PASS" if res.returncode in (0, 5) else "FAIL"
    return _compact_command_output(
        f"VERDICT={verdict}\nexit={res.returncode}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}",
        2200,
    )


def run_smoke_check(command: str, timeout: int = 15) -> str:
    normalized = _normalize_command(command)
    lowered = normalized.lower()
    if any(b in lowered for b in HARD_BLOCKED_COMMANDS + BLOCKED_SUBSTRINGS):
        return "FAIL: Blocked command."
    res = _run_hidden_shell_command(normalized, cwd=AGENT_DIR, timeout=max(3, min(int(timeout or 15), 45)))
    verdict = "PASS" if res.returncode == 0 else "FAIL"
    return (
        f"VERDICT={verdict}\nexit={res.returncode}\n"
        f"STDOUT:\n{_compact_command_output(res.stdout, 800)}\n"
        f"STDERR:\n{_compact_command_output(res.stderr, 500)}"
    )


def run_command(command: str, timeout: int = DEFAULT_CMD_TIMEOUT_SEC, elevated: bool = False) -> str:
    global ACTIVE_TOOL_TAG
    ensure_workspace()
    normalized_cmd = _normalize_command(command)
    lowered = normalized_cmd.lower()
    if any(b in lowered for b in HARD_BLOCKED_COMMANDS + BLOCKED_SUBSTRINGS):
        ui_badge("BLOCKED", RED, normalized_cmd)
        return "ERROR: Blocked unsafe command."
    is_inst = any(kw in lowered for kw in INSTALL_KEYWORDS)
    safe_timeout = max(5, min(int(timeout or (DEFAULT_INSTALL_TIMEOUT_SEC if is_inst else DEFAULT_CMD_TIMEOUT_SEC)), 300))
    if elevated or any(m in lowered for m in SYSTEM_PATH_MARKERS):
        ans = input(f"  {CARD_ACCENT}│{RESET} {YELLOW}Elevated command. Allow? (Enter/y/n): {RESET}").strip().lower()
        if ans in ("n", "no"):
            return "DENIED by user."
    prev_tag = ACTIVE_TOOL_TAG
    ACTIVE_TOOL_TAG = "CMD"
    progress_ui = LiveProgressUI(normalized_cmd[:50], is_inst, safe_timeout, "CMD")
    progress_ui.start_ui()
    out_chunks: list[str] = []
    err_chunks: list[str] = []
    exit_code = 1
    try:
        proc = subprocess.Popen(
            ["cmd.exe", "/d", "/s", "/c", normalized_cmd] if os.name == "nt" else normalized_cmd,
            shell=(os.name != "nt"),
            cwd=AGENT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW,
            startupinfo=_hidden_startupinfo(),
        )

        def _pump(pipe: Any, sink: list[str]) -> None:
            if not pipe:
                return
            try:
                for ln in iter(pipe.readline, ""):
                    sink.append(ln)
                    progress_ui.push_line(ln)
            finally:
                pipe.close()

        t1 = threading.Thread(target=_pump, args=(proc.stdout, out_chunks), daemon=True)
        t2 = threading.Thread(target=_pump, args=(proc.stderr, err_chunks), daemon=True)
        t1.start()
        t2.start()
        try:
            exit_code = proc.wait(timeout=safe_timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            exit_code = 124
            err_chunks.append(f"\nTimed out after {safe_timeout}s.")
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
    finally:
        progress_ui.finish_ui(ok=(exit_code == 0))
        ACTIVE_TOOL_TAG = prev_tag
    return _compact_command_output(
        f"exit={exit_code}\nSTDOUT:\n{''.join(out_chunks).strip()}\nSTDERR:\n{''.join(err_chunks).strip()}",
        MAX_COMMAND_OUTPUT_CHARS,
    )


def delegate_helper(task: str) -> str:
    clean_task = (task or "").strip()
    if not clean_task:
        return "ERROR: Empty task."
    cmd = None
    if os.path.isfile(HELPER_BAT):
        cmd = f'call "{HELPER_BAT}" {json.dumps(clean_task)}'
    elif os.path.isfile(HELPER_PY):
        cmd = f'"{sys.executable}" "{HELPER_PY}" {json.dumps(clean_task)}'
    if not cmd:
        return "HELPER UNAVAILABLE: Execute directly using local tools."
    res = _run_hidden_shell_command(cmd, cwd=AGENT_DIR, timeout=HELPER_TIMEOUT_SEC)
    return _compact_command_output(f"{res.stdout}\n{res.stderr}".strip(), 2200)


TOOL_MAP: dict[str, Callable[..., str]] = {
    "set_plan": set_plan,
    "repo_map": repo_map_tool,
    "search_in_files": search_in_files,
    "read_file": read_file,
    "patch_file": patch_file,
    "apply_search_replace": apply_search_replace_tool,
    "write_file": write_file,
    "delete_file": delete_file,
    "run_tests": run_tests,
    "run_smoke_check": run_smoke_check,
    "run_command": run_command,
    "delegate_helper": delegate_helper,
}


def _call_ollama(
    model_name: str,
    messages: list[dict[str, Any]],
    tools: Optional[list[Callable[..., Any]]],
    max_predict: int = NUM_PREDICT,
    on_stall: Optional[Callable[[float], None]] = None,
    spinner_style: Optional[int] = None,
    activity_label: Optional[str] = None,
) -> Any:
    spinner = ThinkingSpinner(label=activity_label or ACTIVE_ACTIVITY_LABEL, on_stall=on_stall, style_index=spinner_style)
    spinner.start_ui()
    try:
        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "tools": tools,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {
                "temperature": 0.0,
                "repeat_penalty": 1.05,
                "num_ctx": NUM_CTX,
                "num_predict": max(256, int(max_predict)),
            },
            "think": False,
        }
        if "timeout" in chat.__code__.co_varnames:
            kwargs["timeout"] = OLLAMA_CALL_TIMEOUT_SEC
        return chat(**kwargs)
    finally:
        spinner.stop_ui()


def run_with_model(model_name: str, base_messages: list[dict[str, Any]], allow_fallback: bool) -> tuple[bool, list[dict[str, Any]]]:
    global ACTIVE_STEP_TAG, ACTIVE_ACTIVITY_LABEL
    last_user_prompt = next(
        (str(m.get("content") or "") for m in reversed(base_messages) if isinstance(m, dict) and m.get("role") == "user"),
        "",
    )
    working = _prune_messages([dict(m) if isinstance(m, dict) else m for m in base_messages])
    working[0] = {"role": "system", "content": build_system_prompt(model_name, last_user_prompt)}
    seen_calls: set[str] = set()
    tools_supported = True

    def _on_stall(_e: float) -> None:
        pass

    try:
        for step in range(MAX_AGENT_STEPS):
            ACTIVE_STEP_TAG = f"S{step + 1}/{MAX_AGENT_STEPS}"
            use_tools = tools_supported and (step < MAX_AGENT_STEPS - 1)
            try:
                resp = _call_ollama(
                    model_name,
                    working,
                    list(TOOL_MAP.values()) if use_tools else None,
                    max_predict=NUM_PREDICT,
                    on_stall=_on_stall,
                    spinner_style=step,
                )
            except Exception as exc:
                if use_tools and "does not support tools" in str(exc).lower():
                    tools_supported = False
                    continue
                render_response_card(model_name, f"Model error: {exc}")
                return True, working
            msg = resp.message
            tool_calls = list(getattr(msg, "tool_calls", None) or []) if use_tools else []
            content = (getattr(msg, "content", None) or "").strip()
            if use_tools and not tool_calls and content:
                recovered, leftover = _extract_inline_tool_calls(content)
                if recovered:
                    tool_calls, content = recovered, leftover
            if allow_fallback and step == 0 and not tool_calls and is_refusal(content):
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
                fn_args = _normalize_tool_args(fn_name, tc.function.arguments or {})
                sig = hashlib.sha1(f"{fn_name}:{json.dumps(fn_args, sort_keys=True, default=str)}".encode("utf-8")).hexdigest()
                if sig in seen_calls:
                    working.append({"role": "tool", "tool_name": fn_name, "content": "Duplicate tool call blocked."})
                    continue
                seen_calls.add(sig)
                fn = TOOL_MAP.get(fn_name)
                try:
                    result = fn(**fn_args) if fn else f"ERROR: Unknown tool {fn_name}"
                except Exception as exc:
                    result = f"ERROR: {exc}"
                working.append({"role": "tool", "tool_name": fn_name, "content": str(result)})
        return True, _prune_messages(working)
    finally:
        ACTIVE_STEP_TAG = ""
        ACTIVE_ACTIVITY_LABEL = "Working..."


def agent_turn(messages: list[dict[str, Any]], active_model: str) -> list[dict[str, Any]]:
    last_user = next(
        (str(m.get("content") or "") for m in reversed(messages) if isinstance(m, dict) and m.get("role") == "user"),
        "",
    )
    target_model = select_model_for_prompt(last_user, active_model)
    if target_model != active_model:
        ui_badge("AUTO ROUTE", CYAN, f"{active_model} -> {target_model}")

    allow_fb = target_model != FALLBACK_MODEL
    ok, updated = run_with_model(target_model, messages, allow_fallback=allow_fb)
    if ok:
        return updated

    ui_badge("FALLBACK", YELLOW, f"{target_model} -> {FALLBACK_MODEL}")
    _ok2, updated2 = run_with_model(FALLBACK_MODEL, messages, allow_fallback=False)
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
        try:
            agent_turn(messages, active_model)
        except Exception as exc:
            ui_badge("ERROR", RED, str(exc))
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
            render_help_card()
            continue
        if low_in == "/help+":
            render_help_plus_card(active_model)
            continue
        if low_in.startswith("/add "):
            f_rel = user_in[5:].strip()
            EDITABLE_FILES.add(f_rel)
            READONLY_FILES.discard(f_rel)
            ui_badge("EDIT CTX", GREEN, f_rel)
            continue
        if low_in.startswith("/read "):
            f_rel = user_in[6:].strip()
            READONLY_FILES.add(f_rel)
            ui_badge("READ CTX", CYAN, f_rel)
            continue
        if low_in.startswith("/drop "):
            f_rel = user_in[6:].strip()
            EDITABLE_FILES.discard(f_rel)
            READONLY_FILES.discard(f_rel)
            ui_badge("DROP CTX", YELLOW, f_rel)
            continue
        if low_in == "/files":
            render_response_card(
                active_model,
                "EDITABLE:\n- " + ("\n- ".join(sorted(EDITABLE_FILES)) if EDITABLE_FILES else "(none)")
                + "\n\nREADONLY:\n- " + ("\n- ".join(sorted(READONLY_FILES)) if READONLY_FILES else "(none)"),
            )
            continue
        if low_in == "/map":
            render_response_card(active_model, build_repo_map(max_files=120, force=True))
            continue
        if low_in == "/apply":
            last_ai = next((str(getattr(m, "content", "") or (m.get("content") if isinstance(m, dict) else "")) for m in reversed(messages) if (getattr(m, "role", None) == "assistant" or (isinstance(m, dict) and m.get("role") == "assistant"))), "")
            render_response_card(active_model, json.dumps(apply_search_replace_blocks(last_ai), indent=2))
            continue
        if low_in == "/diff":
            _, diff_out = _run_git(["diff", "--stat"])
            _, diff_body = _run_git(["diff"])
            render_response_card(active_model, (diff_out + "\n\n" + diff_body[:6000]).strip() or "(no diff)")
            continue
        if low_in == "/commit" or low_in.startswith("/commit "):
            msg = user_in[7:].strip() or "agent(v2): manual checkpoint"
            _run_git(["add", "-A"])
            code, out = _run_git(["commit", "-m", msg])
            ui_badge("GIT" if code == 0 else "GIT ERR", GREEN if code == 0 else RED, out or msg)
            continue
        if low_in == "/undo":
            code, out = _run_git(["revert", "--no-edit", "HEAD"])
            ui_badge("UNDO" if code == 0 else "UNDO ERR", GREEN if code == 0 else RED, out)
            continue
        if low_in == "/autocommit":
            AUTO_COMMIT = not AUTO_COMMIT
            ui_badge("AUTOCOMMIT", CYAN, "ON" if AUTO_COMMIT else "OFF")
            continue
        if low_in == "/test":
            render_response_card(active_model, run_tests())
            continue
        if low_in == "/auto":
            AUTO_ROUTE = not AUTO_ROUTE
            ui_badge("AUTO ROUTE", CYAN, f"auto-switching {'ON' if AUTO_ROUTE else 'OFF'}")
            continue
        if low_in == "/coder":
            AUTO_ROUTE = False
            active_model = CODER_MODEL
            ui_badge("MODEL", CYAN, f"active -> {active_model} (coding, auto-route OFF)")
            continue
        if low_in == "/uncensored":
            AUTO_ROUTE = False
            active_model = FALLBACK_MODEL
            ui_badge("MODEL", ROSE, f"active -> {active_model} (uncensored, auto-route OFF)")
            continue
        if low_in == "/heavy":
            AUTO_ROUTE = False
            active_model = HEAVY_MODEL
            ui_badge("MODEL", CYAN, f"active -> {active_model} (heavy, auto-route OFF)")
            continue
        if low_in.startswith("/model "):
            AUTO_ROUTE = False
            active_model = user_in[7:].strip() or active_model
            ui_badge("MODEL", ROSE, f"active -> {active_model} (auto-route OFF)")
            continue
        if low_in == "/prompt" or low_in.startswith("/prompt "):
            init_txt = user_in[7:].strip() if low_in.startswith("/prompt ") else ""
            prompt_txt = open_prompt_window(initial_text=init_txt)
            if not prompt_txt:
                continue
            user_in = prompt_txt
        if low_in == "/config" or low_in.startswith("/config "):
            cfg = apply_config_args(user_in[7:].strip() if low_in.startswith("/config ") else "")
            ui_badge("CONFIG", CYAN, cfg)
            continue
        if low_in in ("/restart", "/ollama-restart"):
            restart_ollama_service(silent=False, warm_model=active_model)
            continue
        if low_in == "/clear":
            TASK_PLAN.clear()
            messages = [{"role": "system", "content": build_system_prompt(active_model)}]
            os.system("cls")
            render_startup_banner(active_model, status_tag="CLEARED")
            continue
        if low_in == "/compact":
            messages = _prune_messages(messages, max_msgs=10)
            ui_badge("COMPACT", CYAN, f"{len(messages)} messages kept")
            continue
        if low_in == "/memory":
            before_c, after_c = consolidate_memory()
            ui_badge("MEMORY", ROSE, f"{after_c} lessons (was {before_c})")
            continue
        if low_in == "/tree":
            print(f"\n{CODE_FG}{build_repo_map(max_files=120, force=True)}{RESET}\n", flush=True)
            continue
        messages.append({"role": "user", "content": user_in})
        try:
            messages = agent_turn(messages, active_model)
        except Exception as exc:
            ui_badge("ERROR", RED, str(exc))


if __name__ == "__main__":
    main()