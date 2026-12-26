"""Main CLI loop, slash commands, agent orchestration, and prompt editor for Local Agent V3.0."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Any

from . import DISPLAY_VERSION, VERSION_LABEL, __version__
from .config import (
    CONFIG_FILE,
    GLOBAL_STATE_DIR,
    REFUSAL_PATTERNS,
    THEMES,
    AgentConfig,
    is_cloud_model,
    is_coding_task,
    load_config,
    resolve_initial_workspace,
    safe_resolve_path,
    save_config,
)
from .git_ops import get_diff, get_status_summary, manual_commit, recent_commits, undo_last_commit
from .llm import LITELLM_AVAILABLE, OLLAMA_AVAILABLE, POPULAR_CLOUD_MODELS, call_llm, check_ollama_health
from .memory import (
    consolidate_memory,
    delete_session,
    ensure_global_state,
    estimate_messages_tokens,
    list_sessions,
    load_memory,
    load_session,
    relevant_lessons_block,
    save_session,
)
from .repomap import TREE_SITTER_AVAILABLE, build_repo_map_data, build_repo_map_text
from .tools import AgentToolbox
from .ui import PROMPT_TOOLKIT_AVAILABLE, AgentUI, enable_vt_and_utf8

try:
    import tkinter as tk
    from tkinter import filedialog
except Exception:
    tk = None
    filedialog = None

AT_FILE_RE = re.compile(r"(?:^|\s)@([^\s\"'`]+)")


def _prompt_via_external_editor(workspace: str, initial_text: str = "") -> str | None:
    tmp_dir = os.path.join(workspace, ".tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, "prompt_input.txt")
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(initial_text)
        npp = shutil.which("notepad++") or shutil.which("notepad++.exe")
        editor = npp or "notepad.exe"
        subprocess.run([editor, tmp_path], check=False)
        with open(tmp_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip() or None
    except Exception:
        return None
    finally:
        try:
            if os.path.isfile(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


def open_prompt_window(workspace: str, title: str = f"{DISPLAY_VERSION} // PROMPT", initial_text: str = "") -> str | None:
    if tk is None:
        return _prompt_via_external_editor(workspace, initial_text)
    submitted: dict[str, Any] = {"text": None}
    try:
        root = tk.Tk()
    except Exception:
        return _prompt_via_external_editor(workspace, initial_text)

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
        fp = filedialog.askopenfilename(initialdir=workspace, title="Load text into prompt")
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
    btn_style = {
        "bg": "#16090C",
        "fg": "#F8FAFC",
        "activebackground": "#3B0D12",
        "activeforeground": "#FFFFFF",
        "relief": "flat",
        "highlightbackground": "#5C161A",
        "highlightthickness": 1,
    }
    tk.Button(footer, text="A-", command=lambda: _zoom(-1), padx=10, pady=6, **btn_style).pack(side="left", padx=(0, 6))
    tk.Button(footer, text="A+", command=lambda: _zoom(1), padx=10, pady=6, **btn_style).pack(side="left", padx=(0, 6))
    tk.Button(footer, text="Load File", command=_load_file, padx=12, pady=6, **btn_style).pack(side="left", padx=(0, 6))
    tk.Button(footer, text="Clear", command=_clear_box, padx=12, pady=6, **btn_style).pack(side="left")
    tk.Button(footer, text="Cancel (Esc)", command=_cancel, padx=14, pady=6, **btn_style).pack(side="right", padx=(8, 0))
    tk.Button(
        footer,
        text="Send (Ctrl+Enter)",
        command=_send,
        bg="#DC2626",
        fg="#FFFFFF",
        activebackground="#EF4444",
        activeforeground="#FFFFFF",
        relief="flat",
        padx=18,
        pady=6,
    ).pack(side="right")

    _update_stats()
    text_box.focus_set()
    root.mainloop()
    return submitted["text"]


def pick_workspace_file(workspace: str, title: str = "Select file for context") -> str | None:
    if filedialog is None or tk is None:
        return None
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        fp = filedialog.askopenfilename(initialdir=workspace, title=title)
        root.destroy()
        if not fp:
            return None
        abs_fp = os.path.abspath(fp)
        root_abs = os.path.abspath(workspace)
        if os.path.commonpath([root_abs, abs_fp]) == root_abs:
            return os.path.relpath(abs_fp, root_abs).replace("\\", "/")
        return None
    except Exception:
        return None


def _summarize_args(args: dict[str, Any]) -> str:
    if not args:
        return ""
    parts: list[str] = []
    for k, v in list(args.items())[:3]:
        s = str(v).replace("\n", "\\n")
        if len(s) > 48:
            s = s[:45] + "…"
        parts.append(f"{k}={s}")
    return " ".join(parts)


class LocalAgentApp:
    """Orchestrates workspace, config, tools, UI, memory, and agent loop."""

    def __init__(self, workspace: str, cfg: AgentConfig) -> None:
        self.workspace = os.path.abspath(workspace)
        self.cfg = cfg
        self.active_model = cfg.primary_model
        self.ui = AgentUI(theme_name=cfg.theme)
        self.toolbox = AgentToolbox(self.workspace, cfg)
        self.editable_files: set[str] = set()
        self.readonly_files: set[str] = set()
        self.messages: list[Any] = []
        self._installed_ollama_models: list[str] = []
        self._ollama_ok: bool | None = None
        self.refresh_ollama_status()
        self.reset_conversation()

    def refresh_ollama_status(self) -> None:
        ok, tags = check_ollama_health()
        self._ollama_ok = ok
        self._installed_ollama_models = tags

    def known_models(self) -> list[str]:
        combined = list(self._installed_ollama_models)
        for m in (self.cfg.primary_model, self.cfg.coder_model, self.cfg.fallback_model, self.cfg.heavy_model):
            if m and m not in combined:
                combined.append(m)
        for m in POPULAR_CLOUD_MODELS:
            if m not in combined:
                combined.append(m)
        return combined

    def _context_files_block(self) -> str:
        parts: list[str] = []
        for tag, files in (("EDITABLE", sorted(self.editable_files)), ("READONLY", sorted(self.readonly_files))):
            for rel in files:
                try:
                    target = safe_resolve_path(self.workspace, rel)
                    if os.path.isfile(target):
                        with open(target, "r", encoding="utf-8", errors="replace") as f:
                            parts.append(f"--- {tag}: {rel} ---\n{f.read()[:10000]}")
                except Exception:
                    continue
        return "\n\n".join(parts)

    def build_system_prompt(self, model_name: str, user_prompt: str = "") -> str:
        lessons_txt = relevant_lessons_block(self.workspace, user_prompt)
        lessons_section = f"\n\n{lessons_txt}" if lessons_txt else ""
        rmap = build_repo_map_text(self.workspace, max_files=90)
        ctx_files = self._context_files_block()
        ctx_section = f"\n\n{ctx_files}" if ctx_files else ""
        return (
            f"You are {DISPLAY_VERSION}, an autonomous local coding & system execution agent running on {model_name}.\n"
            f"Workspace: {self.workspace}\n\n{rmap}{ctx_section}\n\n"
            f"EDITING & VERIFICATION PROTOCOL:\n"
            f"1. Read relevant files (`read_file` or `search_in_files`) before editing.\n"
            f"2. Prefer `patch_file` or `apply_search_replace` (`<<<<<<< SEARCH` / `=======` / `>>>>>>> REPLACE`).\n"
            f"3. Use `write_file` for new files or full rewrites.\n"
            f"4. Verify changes with `run_tests` when appropriate.\n"
            f"5. Be concise, accurate, and show clear diffs or summaries.{lessons_section}"
        )

    def reset_conversation(self) -> None:
        self.messages = [{"role": "system", "content": self.build_system_prompt(self.active_model)}]

    def _prune_messages(self, msgs: list[Any]) -> list[Any]:
        limit = max(6, self.cfg.max_context_messages)
        if len(msgs) <= limit:
            return msgs
        return [msgs[0], *msgs[-(limit - 1) :]]

    def _expand_at_references(self, user_text: str) -> str:
        attached: list[str] = []
        for match in AT_FILE_RE.finditer(user_text):
            rel = match.group(1).strip()
            try:
                target = safe_resolve_path(self.workspace, rel)
                if os.path.isfile(target):
                    norm_rel = os.path.relpath(target, self.workspace).replace("\\", "/")
                    self.readonly_files.add(norm_rel)
                    attached.append(norm_rel)
            except Exception:
                continue
        if attached:
            self.ui.badge("ATTACH", ", ".join(attached), level="accent")
        return user_text

    def select_model_for_prompt(self, user_text: str) -> str:
        if not self.cfg.auto_route or is_cloud_model(self.active_model):
            return self.active_model
        return self.cfg.coder_model if is_coding_task(user_text) else self.cfg.primary_model

    def show_banner(self, status_tag: str = "READY") -> None:
        _, branch, dirty = get_status_summary(self.workspace)
        self.ui.render_banner(
            active_model=self.active_model,
            workspace=self.workspace,
            auto_route=self.cfg.auto_route,
            auto_commit=self.cfg.auto_commit,
            stream=self.cfg.stream,
            ctx_count=len(self.editable_files) + len(self.readonly_files),
            token_est=estimate_messages_tokens(self.messages),
            git_branch=branch,
            git_dirty=dirty,
            ollama_ok=self._ollama_ok,
            status_tag=status_tag,
            primary_model=self.cfg.primary_model,
            coder_model=self.cfg.coder_model,
            fallback_model=self.cfg.fallback_model,
        )

    def toolbar_text(self) -> str:
        _, branch, dirty = get_status_summary(self.workspace)
        git_part = f"  git:{branch}{'*' if dirty else ''}" if branch else ""
        mode = "CLOUD" if is_cloud_model(self.active_model) else "LOCAL"
        route = "AUTO" if self.cfg.auto_route else "MAN"
        ctx = len(self.editable_files) + len(self.readonly_files)
        tok = estimate_messages_tokens(self.messages)
        ac = "ON" if self.cfg.auto_commit else "OFF"
        return (
            f"  {self.active_model} [{mode}/{route}]{git_part}"
            f"  ctx:{ctx}  ~{tok} tok  autocommit:{ac}  theme:{self.cfg.theme}"
        )

    # ── Agent Loop ──────────────────────────────────────────────────────────────

    def run_with_model(self, model_name: str, base_messages: list[Any], allow_fallback: bool) -> tuple[bool, list[Any]]:
        last_user = next(
            (str(m.get("content") or "") for m in reversed(base_messages) if isinstance(m, dict) and m.get("role") == "user"),
            "",
        )
        working = self._prune_messages([dict(m) if isinstance(m, dict) else m for m in base_messages])
        working[0] = {"role": "system", "content": self.build_system_prompt(model_name, last_user)}
        seen_calls: set[str] = set()
        tool_map = self.toolbox.as_tool_map()
        tools_supported = not is_cloud_model(model_name)

        try:
            for step in range(self.cfg.max_agent_steps):
                self.ui.set_step(f"S{step + 1}/{self.cfg.max_agent_steps}")
                use_tools = tools_supported and (step < self.cfg.max_agent_steps - 1)
                t0 = time.monotonic()

                try:
                    if not use_tools and self.cfg.stream:
                        with self.ui.stream_response_context(model_name) as sc:
                            resp = call_llm(
                                model_name,
                                working,
                                self.cfg,
                                tools=None,
                                on_chunk=sc.append,
                            )
                        msg = resp.message
                        content = (getattr(msg, "content", None) or "").strip()
                        if allow_fallback and step == 0 and any(re.search(p, content.lower()) for p in REFUSAL_PATTERNS):
                            return False, base_messages
                        working.append(msg)
                        if "<<<<<<< SEARCH" in content and ">>>>>>> REPLACE" in content:
                            res = self.toolbox.apply_search_replace_blocks(content)
                            if res["applied"]:
                                self.ui.badge("S/R PATCH", ", ".join(res["applied"]), level="ok")
                            if res["failed"]:
                                self.ui.badge("S/R MISS", "; ".join(res["failed"]), level="warn")
                        return True, self._prune_messages(working)

                    with self.ui.spinner(f"Thinking with {model_name} (step {step + 1}/{self.cfg.max_agent_steps})..."):
                        resp = call_llm(
                            model_name,
                            working,
                            self.cfg,
                            tools=list(tool_map.values()) if use_tools else None,
                        )
                except Exception as exc:
                    if use_tools and "does not support tools" in str(exc).lower():
                        tools_supported = False
                        self.ui.badge("TOOLS", f"{model_name} has no tool support; switching to text mode", level="warn")
                        continue
                    self.ui.response_card(model_name, f"**Model error:** `{exc}`", elapsed_s=time.monotonic() - t0)
                    return True, working

                msg = resp.message
                tool_calls = list(getattr(msg, "tool_calls", None) or []) if use_tools else []
                content = (getattr(msg, "content", None) or "").strip()
                elapsed = time.monotonic() - t0

                if allow_fallback and step == 0 and not tool_calls and any(re.search(p, content.lower()) for p in REFUSAL_PATTERNS):
                    return False, base_messages

                working.append(msg)
                if not tool_calls:
                    if content:
                        if "<<<<<<< SEARCH" in content and ">>>>>>> REPLACE" in content:
                            res = self.toolbox.apply_search_replace_blocks(content)
                            if res["applied"]:
                                self.ui.badge("S/R PATCH", ", ".join(res["applied"]), level="ok")
                        self.ui.response_card(
                            model_name,
                            content,
                            elapsed_s=elapsed,
                            tokens=max(1, (len(content) + 3) // 4),
                        )
                    return True, self._prune_messages(working)

                for tc in tool_calls:
                    fn_name = tc.function.name
                    raw_args = tc.function.arguments or {}
                    if isinstance(raw_args, str):
                        try:
                            raw_args = json.loads(raw_args)
                        except Exception:
                            raw_args = {}
                    sig = hashlib.sha1(
                        f"{fn_name}:{json.dumps(raw_args, sort_keys=True, default=str)}".encode()
                    ).hexdigest()
                    if sig in seen_calls:
                        working.append({"role": "tool", "tool_name": fn_name, "content": "Duplicate tool call blocked."})
                        self.ui.badge("DEDUP", f"Skipped duplicate {fn_name}", level="warn")
                        continue
                    seen_calls.add(sig)

                    fn = tool_map.get(fn_name)
                    tc_t0 = time.monotonic()
                    ok = True
                    try:
                        result = str(fn(**raw_args)) if fn else f"ERROR: Unknown tool {fn_name}"
                        if result.startswith("ERROR:"):
                            ok = False
                    except Exception as exc:
                        result = f"ERROR: {exc}"
                        ok = False
                    tc_ms = (time.monotonic() - tc_t0) * 1000.0
                    if self.cfg.show_tool_output:
                        self.ui.tool_card(fn_name, _summarize_args(raw_args), result, tc_ms, ok=ok)
                    working.append({"role": "tool", "tool_name": fn_name, "content": result})

            return True, self._prune_messages(working)
        finally:
            self.ui.set_step("")

    def agent_turn(self, user_text: str) -> None:
        expanded = self._expand_at_references(user_text)
        self.messages.append({"role": "user", "content": expanded})
        target_model = self.select_model_for_prompt(expanded)
        if target_model != self.active_model:
            self.ui.badge("AUTO ROUTE", f"{self.active_model} -> {target_model}", level="accent")
        ok, updated = self.run_with_model(target_model, self.messages, allow_fallback=(target_model != self.cfg.fallback_model))
        if ok:
            self.messages = updated
            return
        self.ui.badge("FALLBACK", f"{target_model} -> {self.cfg.fallback_model}", level="warn")
        _, updated2 = self.run_with_model(self.cfg.fallback_model, self.messages, allow_fallback=False)
        self.messages = updated2

    # ── Slash Commands ──────────────────────────────────────────────────────────

    def show_doctor(self) -> None:
        self.refresh_ollama_status()
        is_repo, branch, dirty = get_status_summary(self.workspace)
        api_keys = [k for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY", "GROQ_API_KEY") if os.getenv(k)]
        rows = [
            ["Version", f"{DISPLAY_VERSION} ({__version__})", "OK"],
            ["Workspace", self.workspace, "OK" if os.path.isdir(self.workspace) else "ERR"],
            ["Ollama", f"{len(self._installed_ollama_models)} models" if self._ollama_ok else "unreachable", "OK" if self._ollama_ok else "WARN"],
            ["LiteLLM", "installed" if LITELLM_AVAILABLE else "missing", "OK" if LITELLM_AVAILABLE else "WARN"],
            ["Tree-Sitter AST", "enabled" if TREE_SITTER_AVAILABLE else "python-ast fallback", "OK" if TREE_SITTER_AVAILABLE else "WARN"],
            ["prompt_toolkit", "enabled" if PROMPT_TOOLKIT_AVAILABLE else "basic input()", "OK" if PROMPT_TOOLKIT_AVAILABLE else "WARN"],
            ["Git", f"branch {branch} ({dirty} dirty)" if is_repo else "not a git repo", "OK" if is_repo else "INFO"],
            ["Cloud API keys", ", ".join(api_keys) if api_keys else "(none set)", "OK" if api_keys else "INFO"],
            ["Config file", CONFIG_FILE, "OK" if os.path.isfile(CONFIG_FILE) else "DEFAULT"],
        ]
        self.ui.render_table(
            "◆ SYSTEM DOCTOR",
            [("Component", "bold"), ("Details", ""), ("Status", "bold")],
            rows,
        )

    def show_status(self) -> None:
        is_repo, branch, dirty = get_status_summary(self.workspace)
        commits = recent_commits(self.workspace, limit=3)
        mem = load_memory(self.workspace)
        rows = [
            ["Active Model", self.active_model],
            ["Mode / Routing", f"{'CLOUD' if is_cloud_model(self.active_model) else 'LOCAL'} / {'AUTO' if self.cfg.auto_route else 'MANUAL'}"],
            ["Workspace", self.workspace],
            ["Git", f"{branch} ({dirty} dirty)" if is_repo else "not a git repo"],
            ["Last Commit", commits[0] if commits else "(none)"],
            ["Context Files", f"{len(self.editable_files)} editable, {len(self.readonly_files)} read-only"],
            ["Conversation", f"{len(self.messages)} messages (~{estimate_messages_tokens(self.messages)} tok)"],
            ["Memory Lessons", str(len(mem.get("lessons") or []))],
            ["Streaming / AutoCommit", f"stream={'ON' if self.cfg.stream else 'OFF'} · autocommit={'ON' if self.cfg.auto_commit else 'OFF'}"],
            ["Theme", self.cfg.theme],
        ]
        self.ui.render_table("◆ SESSION STATUS", [("Metric", "bold"), ("Value", "")], rows)

    def show_models(self) -> None:
        self.refresh_ollama_status()
        rows: list[list[str]] = []
        for tag in self._installed_ollama_models:
            mark = "● active" if tag == self.active_model else "local"
            rows.append([tag, "Ollama", mark])
        for tag in POPULAR_CLOUD_MODELS:
            mark = "● active" if tag == self.active_model else "cloud"
            rows.append([tag, "LiteLLM", mark])
        if not self._installed_ollama_models:
            rows.insert(0, [self.cfg.primary_model, "Ollama (offline)", "configured"])
        self.ui.render_table(
            "◆ AVAILABLE MODELS",
            [("Model Tag", "bold"), ("Provider", ""), ("Status", "")],
            rows,
        )

    def handle_command(self, user_in: str) -> str | bool:
        """Handle slash commands. Returns False to exit, True if handled, or prompt string to send to LLM."""
        low = re.sub(r"\s+", " ", user_in.lower()).strip()

        if low in ("/exit", "/quit", "exit", "quit"):
            return False

        if low == "/help":
            self.show_banner(status_tag="HELP")
            return True

        if low == "/status":
            self.show_status()
            return True

        if low == "/doctor":
            self.show_doctor()
            return True

        if low == "/models":
            self.show_models()
            return True

        if low == "/prompt" or low.startswith("/prompt "):
            initial = user_in[7:].strip() if low.startswith("/prompt ") else ""
            prompt_txt = open_prompt_window(self.workspace, initial_text=initial)
            if not prompt_txt:
                self.ui.badge("PROMPT", "cancelled", level="muted")
                return True
            return prompt_txt

        if low == "/add" or low.startswith("/add "):
            f = user_in[4:].strip() if low.startswith("/add ") else (pick_workspace_file(self.workspace, "Add editable file") or "")
            if not f:
                self.ui.badge("ADD CTX", "cancelled", level="muted")
                return True
            try:
                safe_resolve_path(self.workspace, f)
                self.editable_files.add(f)
                self.readonly_files.discard(f)
                self.ui.badge("EDIT CTX", f, level="ok")
            except Exception as exc:
                self.ui.badge("ADD ERR", str(exc), level="error")
            return True

        if low.startswith("/read "):
            f = user_in[6:].strip()
            try:
                safe_resolve_path(self.workspace, f)
                self.readonly_files.add(f)
                self.ui.badge("READ CTX", f, level="accent")
            except Exception as exc:
                self.ui.badge("READ ERR", str(exc), level="error")
            return True

        if low == "/drop" or low.startswith("/drop "):
            f = user_in[5:].strip() if low.startswith("/drop ") else ""
            if not f:
                self.editable_files.clear()
                self.readonly_files.clear()
                self.ui.badge("DROP CTX", "all files cleared", level="warn")
                return True
            self.editable_files.discard(f)
            self.readonly_files.discard(f)
            self.ui.badge("DROP CTX", f, level="warn")
            return True

        if low == "/files":
            rows = [[f, "EDITABLE"] for f in sorted(self.editable_files)]
            rows += [[f, "READ-ONLY"] for f in sorted(self.readonly_files)]
            if not rows:
                self.ui.badge("FILES", "No files in context. Use /add <file> or @file.", level="muted")
            else:
                self.ui.render_table("◆ ACTIVE CONTEXT FILES", [("Path", "bold"), ("Mode", "")], rows)
            return True

        if low == "/tree":
            self.ui.render_tree(self.workspace)
            return True

        if low == "/map":
            rows_data = build_repo_map_data(self.workspace, max_files=140, force=True)
            rows = [
                [r["path"], ", ".join((r.get("symbols") or [])[:5]) or "(no symbols)"]
                for r in rows_data[:60]
            ]
            self.ui.render_table(
                f"◆ AST REPO MAP ({len(rows_data)} files)",
                [("File", "bold"), ("Top Symbols", "")],
                rows,
            )
            return True

        if low.startswith("/grep "):
            query = user_in[6:].strip()
            res = self.toolbox.search_in_files(query)
            self.ui.response_card("grep", f"```text\n{res}\n```")
            return True

        if low == "/apply":
            last_ai = next(
                (
                    str(getattr(m, "content", "") or (m.get("content") if isinstance(m, dict) else ""))
                    for m in reversed(self.messages)
                    if (getattr(m, "role", None) == "assistant" or (isinstance(m, dict) and m.get("role") == "assistant"))
                ),
                "",
            )
            res = self.toolbox.apply_search_replace_blocks(last_ai)
            self.ui.response_card("apply", f"```json\n{json.dumps(res, indent=2)}\n```")
            return True

        if low == "/diff":
            stat, patch = get_diff(self.workspace)
            self.ui.render_diff(patch, stat_text=stat)
            return True

        if low == "/commit" or low.startswith("/commit "):
            msg = user_in[7:].strip()
            ok, out = manual_commit(self.workspace, msg)
            self.ui.badge("GIT COMMIT" if ok else "GIT", out, level="ok" if ok else "warn")
            return True

        if low == "/undo":
            ok, out = undo_last_commit(self.workspace)
            self.ui.badge("UNDO" if ok else "UNDO ERR", out, level="ok" if ok else "error")
            return True

        if low == "/autocommit":
            self.cfg.auto_commit = not self.cfg.auto_commit
            save_config(self.cfg)
            self.ui.badge("AUTOCOMMIT", "ON" if self.cfg.auto_commit else "OFF", level="accent")
            return True

        if low == "/stream":
            self.cfg.stream = not self.cfg.stream
            save_config(self.cfg)
            self.ui.badge("STREAM", "ON" if self.cfg.stream else "OFF", level="accent")
            return True

        if low == "/test":
            with self.ui.spinner("Running syntax checks & tests..."):
                res = self.toolbox.run_tests()
            lvl = "ok" if "VERDICT=PASS" in res else "error"
            self.ui.badge("TESTS", "PASS" if lvl == "ok" else "FAIL", level=lvl)
            self.ui.response_card("test-runner", f"```text\n{res}\n```")
            return True

        if low.startswith("/run "):
            cmd = user_in[5:].strip()
            with self.ui.spinner(f"Running: {cmd}"):
                res = self.toolbox.run_command(cmd)
            self.ui.response_card("shell", f"```text\n{res}\n```")
            return True

        if low == "/auto":
            self.cfg.auto_route = not self.cfg.auto_route
            save_config(self.cfg)
            self.ui.badge("AUTO ROUTE", "ON" if self.cfg.auto_route else "OFF", level="accent")
            return True

        if low == "/coder":
            self.cfg.auto_route = False
            self.active_model = self.cfg.coder_model
            self.ui.badge("MODEL", self.active_model, level="accent")
            return True

        if low == "/uncensored":
            self.cfg.auto_route = False
            self.active_model = self.cfg.fallback_model
            self.ui.badge("MODEL", self.active_model, level="info")
            return True

        if low == "/heavy":
            self.cfg.auto_route = False
            self.active_model = self.cfg.heavy_model
            self.ui.badge("MODEL", self.active_model, level="accent")
            return True

        if low.startswith("/model "):
            target = user_in[7:].strip()
            if target:
                self.cfg.auto_route = False
                self.active_model = target
                self.ui.badge("MODEL", self.active_model, level="accent")
            return True

        if low == "/theme" or low.startswith("/theme "):
            arg = user_in[6:].strip().lower()
            if not arg or arg not in THEMES:
                self.ui.badge("THEMES", f"Available: {', '.join(THEMES.keys())} (current: {self.cfg.theme})", level="info")
                return True
            self.cfg.theme = arg
            save_config(self.cfg)
            self.ui.set_theme(arg)
            self.ui.badge("THEME", f"Switched to '{arg}'", level="ok")
            return True

        if low == "/config":
            rows = [[k, str(v)] for k, v in self.cfg.to_dict().items() if k != "extra"]
            self.ui.render_table(f"◆ CONFIG ({CONFIG_FILE})", [("Key", "bold"), ("Value", "")], rows)
            return True

        if low == "/save" or low.startswith("/save "):
            name = user_in[5:].strip()
            saved = save_session(name, self.messages, self.active_model, self.workspace, self.editable_files, self.readonly_files)
            self.ui.badge("SAVED", f"Session '{saved}'", level="ok")
            return True

        if low.startswith("/load "):
            name = user_in[6:].strip()
            try:
                data = load_session(name)
                self.messages = data.get("messages") or []
                self.active_model = data.get("model") or self.active_model
                self.editable_files = set(data.get("editable_files") or [])
                self.readonly_files = set(data.get("readonly_files") or [])
                self.ui.badge("LOADED", f"Session '{name}' ({len(self.messages)} messages)", level="ok")
            except Exception as exc:
                self.ui.badge("LOAD ERR", str(exc), level="error")
            return True

        if low == "/sessions":
            items = list_sessions()
            if not items:
                self.ui.badge("SESSIONS", "No saved sessions yet. Use /save <name>.", level="muted")
            else:
                rows = [[it["name"], it["model"], str(it["messages"]), it["saved_at"]] for it in items]
                self.ui.render_table(
                    "◆ SAVED SESSIONS",
                    [("Name", "bold"), ("Model", ""), ("Msgs", ""), ("Saved At", "")],
                    rows,
                )
            return True

        if low.startswith("/delsession "):
            name = user_in[12:].strip()
            ok = delete_session(name)
            self.ui.badge("SESSION", f"Deleted '{name}'" if ok else f"'{name}' not found", level="ok" if ok else "warn")
            return True

        if low.startswith("/cd "):
            raw_path = user_in[4:].strip().strip('"').strip("'")
            cand = os.path.abspath(os.path.expanduser(raw_path if os.path.isabs(raw_path) else os.path.join(self.workspace, raw_path)))
            if not os.path.isdir(cand):
                self.ui.badge("CD ERR", f"Not a directory: {cand}", level="error")
                return True
            self.workspace = cand
            self.toolbox.set_workspace(cand)
            self.editable_files.clear()
            self.readonly_files.clear()
            self.reset_conversation()
            self.ui.badge("WORKSPACE", self.workspace, level="ok")
            return True

        if low == "/memory":
            before, after = consolidate_memory(self.workspace, max_lessons=self.cfg.max_lessons)
            mem = load_memory(self.workspace, max_lessons=self.cfg.max_lessons)
            lessons = mem.get("lessons") or []
            if not lessons:
                self.ui.badge("MEMORY", f"{after} lessons (was {before})", level="muted")
            else:
                rows = [[str(x.get("kind", "")), str(x.get("count", 1)), str(x.get("summary", ""))[:72]] for x in lessons[-15:]]
                self.ui.render_table(
                    f"◆ PERSISTENT MEMORY ({after} lessons, was {before})",
                    [("Kind", "bold"), ("Hits", ""), ("Summary", "")],
                    rows,
                )
            return True

        if low == "/clear":
            self.reset_conversation()
            os.system("cls" if os.name == "nt" else "clear")
            self.show_banner(status_tag="CLEARED")
            return True

        return user_in

    def repl(self) -> None:
        self.show_banner(status_tag="READY")
        while True:
            try:
                raw_in = self.ui.read_prompt(
                    get_workspace=lambda: self.workspace,
                    get_toolbar_text=self.toolbar_text,
                    get_models=self.known_models,
                )
            except (EOFError, KeyboardInterrupt):
                self.ui.console.print(f"\n  [bold {self.ui.theme.primary}]{DISPLAY_VERSION} offline.[/bold {self.ui.theme.primary}]")
                break
            user_in = raw_in.strip()
            if not user_in:
                continue
            outcome = self.handle_command(user_in)
            if outcome is False:
                self.ui.console.print(f"\n  [bold {self.ui.theme.primary}]{DISPLAY_VERSION} offline.[/bold {self.ui.theme.primary}]")
                break
            if outcome is True:
                continue
            try:
                self.agent_turn(str(outcome))
            except Exception as exc:
                self.ui.badge("ERROR", str(exc), level="error")


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="agent",
        description=f"{DISPLAY_VERSION} — Autonomous Local & Cloud CLI Coding Agent",
    )
    parser.add_argument("prompt", nargs="*", help="Optional one-shot prompt to execute non-interactively.")
    parser.add_argument("-m", "--model", help="Override active model (Ollama tag or LiteLLM provider/model).")
    parser.add_argument("-C", "--cwd", help="Workspace directory to operate in.")
    parser.add_argument("--theme", choices=list(THEMES.keys()), help="UI color theme.")
    parser.add_argument("--no-auto", action="store_true", help="Disable automatic primary/coder routing.")
    parser.add_argument("--no-autocommit", action="store_true", help="Disable automatic post-edit git commits.")
    parser.add_argument("--no-stream", action="store_true", help="Disable live token streaming.")
    parser.add_argument("--doctor", action="store_true", help="Run environment diagnostics and exit.")
    parser.add_argument("-v", "--version", action="store_true", help="Print version and exit.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    enable_vt_and_utf8()
    ensure_global_state()
    args = parse_cli_args(argv)

    if args.version:
        print(f"{DISPLAY_VERSION} ({__version__})")
        return 0

    cfg = load_config()
    if args.theme:
        cfg.theme = args.theme
    if args.no_auto:
        cfg.auto_route = False
    if args.no_autocommit:
        cfg.auto_commit = False
    if args.no_stream:
        cfg.stream = False

    workspace = resolve_initial_workspace(args.cwd)
    app = LocalAgentApp(workspace, cfg)

    if args.model:
        app.active_model = args.model
        app.cfg.auto_route = False

    if args.doctor:
        app.show_doctor()
        return 0

    if args.prompt:
        one_shot = " ".join(args.prompt).strip()
        if one_shot:
            app.show_banner(status_tag="TASK")
            app.agent_turn(one_shot)
        return 0

    app.repl()
    return 0
