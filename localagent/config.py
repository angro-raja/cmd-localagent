"""Configuration, themes, workspace resolution, and constants for Local Agent V3.0."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from . import APP_NAME, VERSION_LABEL

HOME_DIR = os.path.abspath(os.path.expanduser("~"))
AGENT_HOME = os.path.join(HOME_DIR, "local-agent")
GLOBAL_STATE_DIR = os.path.join(HOME_DIR, ".localagent")
CONFIG_FILE = os.path.join(GLOBAL_STATE_DIR, "config.json")
HISTORY_FILE = os.path.join(GLOBAL_STATE_DIR, "history.txt")
SESSIONS_DIR = os.path.join(GLOBAL_STATE_DIR, "sessions")

CLOUD_PREFIXES = (
    "openai/",
    "anthropic/",
    "gemini/",
    "openrouter/",
    "groq/",
    "mistral/",
    "deepseek/",
    "xai/",
    "azure/",
    "bedrock/",
    "cohere/",
    "together_ai/",
    "fireworks_ai/",
)

SKIP_EXTENSIONS = {
    ".whtt", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".bmp", ".svg",
    ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3", ".wav", ".avi", ".mov",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".exe", ".dll", ".so", ".dylib", ".bin",
    ".db", ".sqlite", ".sqlite3", ".log", ".lock", ".pyc", ".pyo", ".class",
    ".pdf", ".docx", ".xlsx", ".pptx",
}

SKIP_DIRS = {
    ".git", ".svn", ".hg", "__pycache__", ".tmp", ".memory", ".localagent",
    "node_modules", ".venv", "venv", "env", "dist", "build", "target", ".next",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
}

CODING_KEYWORDS = (
    "code", "script", "python", "javascript", "typescript", "powershell",
    "bash", "batch", "function", "class ", "bug", "fix", "debug", "error",
    "traceback", "exception", "compile", "syntax", "refactor", "patch",
    "api", "sql", "html", "css", "json", "yaml", "docker", "regex", "git",
    "test", "pytest", "unittest", "lint", "build", "deploy", "module",
    ".py", ".js", ".ts", ".tsx", ".jsx", ".ps1", ".bat", ".sh", ".cpp",
    ".c", ".h", ".cs", ".go", ".rs", ".java", ".rb", ".php",
    "kood", "skript", "paranda", "viga", "funktsioon", "kirjuta", "loo", "testi",
)

REFUSAL_PATTERNS = (
    r"\bi\s*(?:cannot|can't|won't|will not|am unable to|cannot fulfill|cannot assist)\b",
    r"\bi['’]?m\s*(?:sorry|unable|not able)\b",
    r"\bas an ai\b",
)

BLOCKED_SUBSTRINGS = (
    "shutdown", "restart-computer", "stop-computer", "wsl --shutdown",
    "bcdedit", "diskpart", "reg delete", "docker system prune", "docker volume prune",
    "rm -rf /", "rm -rf ~", "mkfs.", ":(){:|:&};:",
)

HARD_BLOCKED_COMMANDS = (
    "format ", "del /s /q c:\\", "rd /s /q c:\\", "rmdir /s /q c:\\",
)


@dataclass(frozen=True)
class Theme:
    name: str
    primary: str      # main accent
    secondary: str    # subtle accent
    accent: str       # highlights / cyan-ish
    success: str
    warning: str
    error: str
    muted: str
    text: str
    border: str
    border_soft: str
    code_bg: str
    panel_bg: str
    prompt_fg: str
    toolbar_bg: str


THEMES: dict[str, Theme] = {
    "crimson": Theme(
        name="crimson",
        primary="#EF4444",
        secondary="#FB7185",
        accent="#22D3EE",
        success="#34D399",
        warning="#FBBF24",
        error="#F43F5E",
        muted="#94A3B8",
        text="#F8FAFC",
        border="#B91C1C",
        border_soft="#5C161A",
        code_bg="#240C10",
        panel_bg="#16090C",
        prompt_fg="#FB7185",
        toolbar_bg="#1A0B0E",
    ),
    "cyber": Theme(
        name="cyber",
        primary="#22D3EE",
        secondary="#A78BFA",
        accent="#F472B6",
        success="#34D399",
        warning="#FBBF24",
        error="#FB7185",
        muted="#94A3B8",
        text="#F1F5F9",
        border="#0891B2",
        border_soft="#1E293B",
        code_bg="#0F172A",
        panel_bg="#0B1120",
        prompt_fg="#22D3EE",
        toolbar_bg="#0F172A",
    ),
    "emerald": Theme(
        name="emerald",
        primary="#10B981",
        secondary="#6EE7B7",
        accent="#38BDF8",
        success="#4ADE80",
        warning="#FACC15",
        error="#FB7185",
        muted="#94A3B8",
        text="#F0FDF4",
        border="#047857",
        border_soft="#14532D",
        code_bg="#052E16",
        panel_bg="#071F14",
        prompt_fg="#34D399",
        toolbar_bg="#0A291B",
    ),
    "amber": Theme(
        name="amber",
        primary="#F59E0B",
        secondary="#FCD34D",
        accent="#38BDF8",
        success="#4ADE80",
        warning="#FB923C",
        error="#F87171",
        muted="#A8A29E",
        text="#FAFAF9",
        border="#B45309",
        border_soft="#451A03",
        code_bg="#1C1917",
        panel_bg="#14110F",
        prompt_fg="#FBBF24",
        toolbar_bg="#1C1612",
    ),
    "nord": Theme(
        name="nord",
        primary="#88C0D0",
        secondary="#81A1C1",
        accent="#B48EAD",
        success="#A3BE8C",
        warning="#EBCB8B",
        error="#BF616A",
        muted="#6E7A8A",
        text="#ECEFF4",
        border="#4C566A",
        border_soft="#3B4252",
        code_bg="#2E3440",
        panel_bg="#242933",
        prompt_fg="#88C0D0",
        toolbar_bg="#2E3440",
    ),
}


def get_theme(name: str) -> Theme:
    return THEMES.get((name or "").strip().lower(), THEMES["crimson"])


def _env_bool(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class AgentConfig:
    primary_model: str = "qwen3.5:9b"
    coder_model: str = "qwen2.5-coder:14b"
    fallback_model: str = "dolphin-llama3:8b"
    heavy_model: str = "gemini-4-hydrogen"
    auto_route: bool = True
    auto_commit: bool = True
    stream: bool = True
    show_tool_output: bool = True
    confirm_risky_commands: bool = False
    theme: str = "crimson"
    temperature: float = 0.0
    num_ctx: int = 8192
    num_predict: int = 2048
    max_agent_steps: int = 16
    command_timeout: int = 30
    ollama_keep_alive: str = "10m"
    ollama_timeout: float = 180.0
    max_context_messages: int = 20
    max_file_read_chars: int = 32000
    max_command_output_chars: int = 4000
    max_search_file_bytes: int = 350_000
    max_search_matches: int = 50
    max_lessons: int = 100
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_config() -> AgentConfig:
    cfg = AgentConfig()
    if os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for key, val in data.items():
                    if hasattr(cfg, key) and key != "extra":
                        setattr(cfg, key, val)
        except Exception:
            pass

    # Environment variable overrides (backward compatible with V2.0)
    cfg.primary_model = os.getenv("LOCAL_AGENT_PRIMARY_MODEL", cfg.primary_model)
    cfg.coder_model = os.getenv("LOCAL_AGENT_CODER_MODEL", cfg.coder_model)
    cfg.fallback_model = os.getenv("LOCAL_AGENT_FALLBACK_MODEL", cfg.fallback_model)
    cfg.heavy_model = os.getenv("LOCAL_AGENT_HEAVY_MODEL", cfg.heavy_model)
    cfg.auto_commit = _env_bool("LOCAL_AGENT_AUTOCOMMIT", cfg.auto_commit)
    cfg.auto_route = _env_bool("LOCAL_AGENT_AUTO_ROUTE", cfg.auto_route)
    cfg.stream = _env_bool("LOCAL_AGENT_STREAM", cfg.stream)
    cfg.theme = os.getenv("LOCAL_AGENT_THEME", cfg.theme)
    if cfg.theme not in THEMES:
        cfg.theme = "crimson"
    return cfg


def save_config(cfg: AgentConfig) -> None:
    os.makedirs(GLOBAL_STATE_DIR, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg.to_dict(), f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_FILE)


def is_cloud_model(model_name: str) -> bool:
    low = (model_name or "").strip().lower()
    return any(low.startswith(p) for p in CLOUD_PREFIXES)


def is_coding_task(text: str) -> bool:
    low = (text or "").lower()
    if "```" in low or "<<<<<<< search" in low:
        return True
    for kw in CODING_KEYWORDS:
        if kw.startswith(".") or " " in kw:
            if kw in low:
                return True
        elif re.search(rf"\b{re.escape(kw)}\b", low):
            return True
    return False


def resolve_initial_workspace(explicit_cwd: str | None = None) -> str:
    """Resolve workspace: explicit --cwd, current project dir, or ~/local-agent."""
    if explicit_cwd:
        target = os.path.abspath(os.path.expanduser(explicit_cwd))
        os.makedirs(target, exist_ok=True)
        return target

    env_cwd = os.getenv("LOCAL_AGENT_WORKSPACE")
    if env_cwd:
        target = os.path.abspath(os.path.expanduser(env_cwd))
        os.makedirs(target, exist_ok=True)
        return target

    cwd = os.path.abspath(os.getcwd())
    low = cwd.lower().rstrip("\\/")
    # If launched from system folders or user home root, default to ~/local-agent
    system_roots = {
        HOME_DIR.lower().rstrip("\\/"),
        "c:\\windows",
        "c:\\windows\\system32",
        "c:\\program files",
        "c:\\program files (x86)",
        "c:",
        "/",
    }
    if low in system_roots:
        os.makedirs(AGENT_HOME, exist_ok=True)
        return AGENT_HOME
    return cwd


def safe_resolve_path(workspace: str, filepath: str, allow_subdirs: bool = True) -> str:
    """Resolve a path strictly inside workspace, preventing traversal."""
    root_abs = os.path.abspath(workspace)
    cleaned = str(filepath or "").strip().strip('"').strip("'").replace("/", os.sep).replace("\\", os.sep)
    if not cleaned:
        raise ValueError("Invalid empty filepath.")
    if os.path.isabs(cleaned) or re.match(r"^[a-zA-Z]:", cleaned):
        abs_cand = os.path.abspath(cleaned)
        if os.path.commonpath([root_abs, abs_cand]) == root_abs:
            return abs_cand
        raise ValueError(f"Blocked path outside workspace ({root_abs}): {filepath}")
    parts = [p for p in cleaned.split(os.sep) if p and p != "."]
    if not parts:
        return root_abs
    if any(p == ".." for p in parts):
        raise ValueError("Path traversal blocked ('..').")
    if not allow_subdirs and len(parts) > 1:
        raise ValueError("Subdirectories are not allowed.")
    target = os.path.abspath(os.path.join(root_abs, *parts))
    if os.path.commonpath([root_abs, target]) != root_abs:
        raise ValueError(f"Blocked path outside workspace ({root_abs}): {filepath}")
    return target


def app_banner_title() -> str:
    return f"{APP_NAME} {VERSION_LABEL}"
