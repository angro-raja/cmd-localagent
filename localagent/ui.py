"""Rich + prompt_toolkit Terminal UI for Local Agent V3.0."""

from __future__ import annotations

import datetime
import os
import sys
import time
from typing import Any, Callable

from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from . import APP_NAME, DISPLAY_VERSION, VERSION_LABEL
from .config import (
    HISTORY_FILE,
    SKIP_DIRS,
    SKIP_EXTENSIONS,
    THEMES,
    Theme,
    get_theme,
    is_cloud_model,
)

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.styles import Style as PTStyle
    PROMPT_TOOLKIT_AVAILABLE = True
except Exception:
    PROMPT_TOOLKIT_AVAILABLE = False
    PromptSession = None  # type: ignore
    Completer = object  # type: ignore
    Completion = None  # type: ignore

SLASH_COMMANDS: list[tuple[str, str]] = [
    ("/help", "Show full command reference & dashboard"),
    ("/status", "Show live system, git, context & token stats"),
    ("/models", "List installed Ollama & popular cloud models"),
    ("/model", "Switch model: /model <tag or provider/model>"),
    ("/auto", "Toggle automatic primary/coder routing"),
    ("/coder", "Switch to CODER_MODEL"),
    ("/uncensored", "Switch to FALLBACK_MODEL"),
    ("/heavy", "Switch to HEAVY_MODEL"),
    ("/stream", "Toggle live streaming output"),
    ("/add", "Add editable file to context (/add [file])"),
    ("/read", "Add read-only file to context (/read <file>)"),
    ("/drop", "Drop file from context (/drop [file])"),
    ("/files", "List active editable & read-only context files"),
    ("/tree", "Show workspace directory tree"),
    ("/map", "Rebuild & view multi-language AST Repo Map"),
    ("/grep", "Search text across workspace (/grep <query>)"),
    ("/apply", "Apply SEARCH/REPLACE blocks from last reply"),
    ("/diff", "Show colorized git diff & stats"),
    ("/commit", "Stage all & commit (/commit [message])"),
    ("/undo", "Revert last commit (git revert --no-edit HEAD)"),
    ("/autocommit", "Toggle automatic post-edit git commits"),
    ("/test", "Run syntax checks + project test suite"),
    ("/run", "Execute shell command (/run <cmd>)"),
    ("/prompt", "Open large Tkinter prompt editor window"),
    ("/save", "Save conversation session (/save [name])"),
    ("/load", "Load saved session (/load <name>)"),
    ("/sessions", "List all saved conversation sessions"),
    ("/memory", "View & consolidate persistent lessons"),
    ("/theme", f"Switch UI theme ({', '.join(THEMES.keys())})"),
    ("/config", "Show or inspect active configuration"),
    ("/doctor", "Run diagnostics (Ollama, API keys, git, AST)"),
    ("/cd", "Switch workspace directory (/cd <path>)"),
    ("/clear", "Reset conversation, clear screen, redraw UI"),
    ("/exit", "Exit Local Agent V3.0"),
]


def enable_vt_and_utf8() -> None:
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


def now_clock() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def _truncate_path(path: str, max_len: int = 44) -> str:
    if len(path) <= max_len:
        return path
    return "…" + path[-(max_len - 1):]


class AgentCompleter(Completer):
    """Autocomplete for /slash commands, /theme values, and @workspace/files."""

    def __init__(self, get_workspace: Callable[[], str], get_models: Callable[[], list[str]] | None = None) -> None:
        self.get_workspace = get_workspace
        self.get_models = get_models

    def _workspace_files(self, prefix: str) -> list[str]:
        ws = self.get_workspace()
        matches: list[str] = []
        pref_low = prefix.lower().replace("\\", "/")
        for root, dirs, files in os.walk(ws):
            dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
            for fn in sorted(files):
                if os.path.splitext(fn)[1].lower() in SKIP_EXTENSIONS:
                    continue
                rel = os.path.relpath(os.path.join(root, fn), ws).replace("\\", "/")
                if not pref_low or pref_low in rel.lower():
                    matches.append(rel)
                    if len(matches) >= 35:
                        return matches
        return matches

    def get_completions(self, document, complete_event):  # type: ignore[override]
        text = document.text_before_cursor
        if not text:
            return

        # /command autocomplete
        if text.startswith("/") and " " not in text:
            low = text.lower()
            for cmd, desc in SLASH_COMMANDS:
                if cmd.startswith(low):
                    yield Completion(cmd, start_position=-len(text), display_meta=desc)
            return

        # /theme autocomplete
        if text.lower().startswith("/theme "):
            arg = text[7:].strip().lower()
            for tname in THEMES:
                if tname.startswith(arg):
                    yield Completion(tname, start_position=-len(arg), display_meta=f"Switch to {tname} theme")
            return

        # /add, /read, /drop file autocomplete
        for prefix in ("/add ", "/read ", "/drop "):
            if text.lower().startswith(prefix):
                arg = text[len(prefix):]
                for rel in self._workspace_files(arg):
                    yield Completion(rel, start_position=-len(arg), display_meta="file")
                return

        # /model autocomplete
        if text.lower().startswith("/model ") and self.get_models:
            arg = text[7:].strip().lower()
            for m in self.get_models():
                if not arg or arg in m.lower():
                    yield Completion(m, start_position=-len(arg), display_meta="model")
            return

        # @file inline completion
        at_idx = text.rfind("@")
        if at_idx != -1 and (at_idx == 0 or text[at_idx - 1].isspace()):
            frag = text[at_idx + 1:]
            if " " not in frag:
                for rel in self._workspace_files(frag):
                    yield Completion(rel, start_position=-len(frag), display_meta="attach file")


class AgentUI:
    """High-polish terminal UI controller powered by Rich & prompt_toolkit."""

    def __init__(
        self,
        theme_name: str = "crimson",
        console: Console | None = None,
    ) -> None:
        self.theme: Theme = get_theme(theme_name)
        self.console: Console = console or Console(soft_wrap=False, highlight=False)
        self._prompt_session: Any = None
        self._current_step_tag: str = ""

    def set_theme(self, theme_name: str) -> Theme:
        self.theme = get_theme(theme_name)
        self._prompt_session = None  # force toolbar restyle on next prompt
        return self.theme

    def set_step(self, tag: str) -> None:
        self._current_step_tag = tag

    # ── Banners & Status ────────────────────────────────────────────────────────

    def render_banner(
        self,
        active_model: str,
        workspace: str,
        auto_route: bool,
        auto_commit: bool,
        stream: bool,
        ctx_count: int,
        token_est: int,
        git_branch: str = "",
        git_dirty: int = 0,
        ollama_ok: bool | None = None,
        status_tag: str = "READY",
        primary_model: str = "qwen3.5:9b",
        coder_model: str = "qwen2.5-coder:14b",
        fallback_model: str = "dolphin-llama3:8b",
    ) -> None:
        t = self.theme
        ts = now_clock()
        is_cloud = is_cloud_model(active_model)

        # Header title bar
        title_text = Text()
        title_text.append("◆ ", style=f"bold {t.primary}")
        title_text.append(f"{APP_NAME} ", style=f"bold {t.text}")
        title_text.append(f"{VERSION_LABEL}", style=f"bold {t.secondary}")
        title_text.append("  ")
        if is_cloud:
            title_text.append(" CLOUD ", style=f"bold {t.accent} on {t.panel_bg}")
        else:
            title_text.append(" LOCAL ", style=f"bold {t.secondary} on {t.panel_bg}")
        title_text.append(" ")
        if auto_route:
            title_text.append(" AUTO ", style=f"bold {t.success} on {t.panel_bg}")
        else:
            title_text.append(" MANUAL ", style=f"bold {t.warning} on {t.panel_bg}")
        if stream:
            title_text.append(" ")
            title_text.append(" STREAM ", style=f"bold {t.accent} on {t.panel_bg}")

        subtitle_text = Text()
        subtitle_text.append(f"{status_tag.lower()} · {ts}", style=f"dim {t.muted}")

        # Status grid inside top card
        info = Table.grid(expand=True, padding=(0, 1))
        info.add_column(ratio=1)
        info.add_column(justify="right", no_wrap=True)

        left_meta = Text()
        left_meta.append("model ", style=t.muted)
        left_meta.append(active_model, style=f"bold {t.text}")
        left_meta.append("  ·  dir ", style=t.muted)
        left_meta.append(_truncate_path(workspace, 44), style=t.secondary)

        right_meta = Text(no_wrap=True)
        if git_branch:
            right_meta.append("git ", style=t.muted)
            right_meta.append(git_branch, style=f"bold {t.success if git_dirty == 0 else t.warning}")
            if git_dirty:
                right_meta.append(f"({git_dirty}*)", style=t.warning)
            right_meta.append("  ·  ", style=t.muted)
        right_meta.append("ctx ", style=t.muted)
        right_meta.append(str(ctx_count), style=f"bold {t.success if ctx_count else t.muted}")
        right_meta.append("  ·  tok ", style=t.muted)
        right_meta.append(f"~{token_est}", style=t.text)

        info.add_row(left_meta, right_meta)

        # Second row: routing & live health
        row2 = Text()
        row2.append("base ", style=t.muted)
        row2.append(primary_model, style=t.text)
        row2.append("  ·  coder ", style=t.muted)
        row2.append(coder_model, style=t.accent)
        row2.append("  ·  fallback ", style=t.muted)
        row2.append(fallback_model, style=t.secondary)
        row2.append("  ·  autocommit ", style=t.muted)
        row2.append("ON" if auto_commit else "OFF", style=t.success if auto_commit else t.warning)
        if ollama_ok is not None:
            row2.append("  ·  ollama ", style=t.muted)
            row2.append("● live" if ollama_ok else "○ offline", style=t.success if ollama_ok else t.error)

        header_group = Group(info, row2)

        top_panel = Panel(
            header_group,
            title=title_text,
            title_align="left",
            subtitle=subtitle_text,
            subtitle_align="right",
            border_style=t.border,
            box=box.ROUNDED,
            padding=(0, 1),
        )

        # Command matrix card
        cmds = Table.grid(expand=True, padding=(0, 2))
        cmds.add_column(style=f"bold {t.secondary}", width=9, no_wrap=True)
        cmds.add_column(style=t.text, ratio=1)

        cmds.add_row(
            "CONTEXT",
            Text.from_markup(
                f"[bold]/add[/bold] [dim]edit[/dim]  [bold]/read[/bold] [dim]ro[/dim]  "
                f"[bold]/drop[/bold]  [bold]/files[/bold]  [bold]/tree[/bold]  [bold]/map[/bold]  "
                f"[bold]/grep[/bold]  [dim]@file inline[/dim]"
            ),
        )
        cmds.add_row(
            "CODE",
            Text.from_markup(
                f"[bold]/apply[/bold]  [bold]/diff[/bold]  [bold]/test[/bold]  "
                f"[bold]/commit[/bold]  [bold]/undo[/bold]  [bold]/run[/bold]  [bold]/prompt[/bold] [dim]editor[/dim]"
            ),
        )
        cmds.add_row(
            "SYSTEM",
            Text.from_markup(
                f"[bold]/models[/bold]  [bold]/model[/bold]  [bold]/auto[/bold]  [bold]/save[/bold]  "
                f"[bold]/load[/bold]  [bold]/theme[/bold] [dim]({t.name})[/dim]  [bold]/doctor[/bold]  "
                f"[bold]/clear[/bold]  [bold]/exit[/bold]"
            ),
        )

        cmd_panel = Panel(
            cmds,
            border_style=t.border_soft,
            box=box.ROUNDED,
            padding=(0, 1),
        )

        self.console.print()
        self.console.print(top_panel)
        self.console.print(cmd_panel)
        self.console.print(
            Text(
                "  Tip: Type / for command autocomplete · @ for file attach · Alt+Enter for newline",
                style=f"dim {t.muted}",
            )
        )
        self.console.print()

    # ── Badges & Cards ──────────────────────────────────────────────────────────

    def badge(self, tag: str, detail: str = "", level: str = "info") -> None:
        t = self.theme
        color = {
            "ok": t.success,
            "success": t.success,
            "warn": t.warning,
            "warning": t.warning,
            "error": t.error,
            "err": t.error,
            "accent": t.accent,
            "info": t.secondary,
            "muted": t.muted,
        }.get(level.lower(), t.secondary)

        line = Text()
        line.append("  ▸ ", style=t.primary)
        line.append(f" {tag:<10} ", style=f"bold {color} on {t.panel_bg}")
        line.append(f" {now_clock()} ", style=f"dim {t.muted}")
        if self._current_step_tag:
            line.append(f"[{self._current_step_tag}] ", style=f"bold {t.warning}")
        if detail:
            line.append(detail, style=t.text)
        self.console.print(line)

    def tool_card(
        self,
        name: str,
        args_summary: str,
        result_preview: str,
        elapsed_ms: float,
        ok: bool = True,
    ) -> None:
        t = self.theme
        status_color = t.success if ok else t.error
        status_label = "OK" if ok else "ERR"

        hdr = Text()
        hdr.append("⚙ ", style=t.accent)
        hdr.append(f"{name}", style=f"bold {t.text}")
        if args_summary:
            hdr.append(f"  {args_summary}", style=t.muted)
        hdr.append(f"  · {elapsed_ms:.0f}ms ", style=f"dim {t.muted}")
        hdr.append(f" {status_label} ", style=f"bold {status_color} on {t.panel_bg}")

        body = result_preview.strip()
        if len(body) > 420:
            body = body[:420] + "\n… [truncated]"

        if body:
            self.console.print(
                Panel(
                    Text(body, style=f"dim {t.text}"),
                    title=hdr,
                    title_align="left",
                    border_style=t.border_soft if ok else t.error,
                    box=box.ROUNDED,
                    padding=(0, 1),
                )
            )
        else:
            self.console.print(Text("  ") + hdr)

    def response_card(
        self,
        model_name: str,
        content: str,
        elapsed_s: float | None = None,
        tokens: int | None = None,
    ) -> None:
        t = self.theme
        hdr = Text()
        hdr.append("◆ ", style=f"bold {t.primary}")
        hdr.append(DISPLAY_VERSION, style=f"bold {t.text}")
        hdr.append(" // ", style=t.border)
        hdr.append(model_name, style=f"bold {t.accent if is_cloud_model(model_name) else t.secondary}")

        meta_parts: list[str] = []
        if elapsed_s is not None:
            meta_parts.append(f"{elapsed_s:.1f}s")
        if tokens is not None:
            meta_parts.append(f"~{tokens} tok")
        meta_parts.append(now_clock())
        sub = Text(" · ".join(meta_parts), style=f"dim {t.muted}")

        rendered = Markdown(content.strip() or "(empty response)", code_theme="monokai")
        self.console.print()
        self.console.print(
            Panel(
                rendered,
                title=hdr,
                title_align="left",
                subtitle=sub,
                subtitle_align="right",
                border_style=t.border,
                box=box.ROUNDED,
                padding=(1, 2),
            )
        )
        self.console.print()

    def stream_response_context(self, model_name: str) -> "_StreamCard":
        return _StreamCard(self, model_name)

    def render_diff(self, diff_text: str, stat_text: str = "") -> None:
        t = self.theme
        if not diff_text.strip() and not stat_text.strip():
            self.badge("DIFF", "No uncommitted changes.", level="muted")
            return
        parts: list[Any] = []
        if stat_text.strip():
            parts.append(Text(stat_text.strip(), style=t.muted))
        if diff_text.strip():
            parts.append(Syntax(diff_text.strip(), "diff", theme="monokai", line_numbers=False, word_wrap=True))
        self.console.print()
        self.console.print(
            Panel(
                Group(*parts),
                title=Text("◆ GIT DIFF", style=f"bold {t.primary}"),
                title_align="left",
                border_style=t.border,
                box=box.ROUNDED,
                padding=(0, 1),
            )
        )
        self.console.print()

    def render_table(self, title: str, columns: list[tuple[str, str]], rows: list[list[str]]) -> None:
        t = self.theme
        table = Table(
            title=Text(title, style=f"bold {t.primary}"),
            title_justify="left",
            box=box.ROUNDED,
            border_style=t.border_soft,
            header_style=f"bold {t.secondary}",
            expand=False,
            padding=(0, 1),
        )
        for col_name, col_style in columns:
            table.add_column(col_name, style=col_style)
        for r in rows:
            table.add_row(*r)
        self.console.print()
        self.console.print(table)
        self.console.print()

    def render_tree(self, workspace: str, max_depth: int = 3, max_entries: int = 120) -> None:
        t = self.theme
        root_name = os.path.basename(workspace) or workspace
        tree = Tree(f"[bold {t.primary}]◆ {root_name}[/bold {t.primary}]  [dim {t.muted}]{workspace}[/dim {t.muted}]")
        count = 0

        def _walk(node: Tree, directory: str, depth: int) -> None:
            nonlocal count
            if depth > max_depth or count >= max_entries:
                return
            try:
                entries = sorted(os.listdir(directory), key=lambda x: (not os.path.isdir(os.path.join(directory, x)), x.lower()))
            except OSError:
                return
            for name in entries:
                if count >= max_entries:
                    node.add(f"[dim {t.muted}]… (truncated)[/dim {t.muted}]")
                    return
                full = os.path.join(directory, name)
                if os.path.isdir(full):
                    if name in SKIP_DIRS:
                        continue
                    count += 1
                    branch = node.add(f"[bold {t.accent}]{name}/[/bold {t.accent}]")
                    _walk(branch, full, depth + 1)
                else:
                    if os.path.splitext(name)[1].lower() in SKIP_EXTENSIONS:
                        continue
                    count += 1
                    node.add(f"[{t.text}]{name}[/{t.text}]")

        _walk(tree, workspace, 1)
        self.console.print()
        self.console.print(Panel(tree, border_style=t.border_soft, box=box.ROUNDED, padding=(0, 1)))
        self.console.print()

    def spinner(self, label: str):
        t = self.theme
        return self.console.status(
            f"[bold {t.secondary}]{label}[/bold {t.secondary}]",
            spinner="dots",
            spinner_style=t.primary,
        )

    # ── Prompt input ────────────────────────────────────────────────────────────

    def read_prompt(
        self,
        get_workspace: Callable[[], str],
        get_toolbar_text: Callable[[], str],
        get_models: Callable[[], list[str]] | None = None,
    ) -> str:
        t = self.theme
        if not PROMPT_TOOLKIT_AVAILABLE or not sys.stdin.isatty():
            return input(f"\n  │ YOU » ")

        if self._prompt_session is None:
            os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
            pt_style = PTStyle.from_dict({
                "prompt": f"bold {t.prompt_fg}",
                "bar": f"bold {t.border}",
                "bottom-toolbar": f"bg:{t.toolbar_bg} {t.muted}",
                "completion-menu.completion": f"bg:{t.panel_bg} {t.text}",
                "completion-menu.completion.current": f"bg:{t.primary} #09090B bold",
                "completion-menu.meta.completion": f"bg:{t.panel_bg} {t.muted}",
                "completion-menu.meta.completion.current": f"bg:{t.primary} #09090B",
            })
            self._prompt_session = PromptSession(
                history=FileHistory(HISTORY_FILE),
                auto_suggest=AutoSuggestFromHistory(),
                completer=AgentCompleter(get_workspace, get_models=get_models),
                complete_while_typing=True,
                style=pt_style,
                bottom_toolbar=get_toolbar_text,
            )

        self.console.print()
        return self._prompt_session.prompt(
            [("class:bar", "  │ "), ("class:prompt", "YOU » ")],
            multiline=False,
        )


class _StreamCard:
    """Context manager for live streaming Markdown output inside a Rich Panel."""

    def __init__(self, ui: AgentUI, model_name: str) -> None:
        self.ui = ui
        self.model_name = model_name
        self.buffer = ""
        self.start = time.monotonic()
        self._live: Live | None = None

    def _build_panel(self) -> Panel:
        t = self.ui.theme
        elapsed = time.monotonic() - self.start
        est_tok = max(0, (len(self.buffer) + 3) // 4)
        hdr = Text()
        hdr.append("◆ ", style=f"bold {t.primary}")
        hdr.append(DISPLAY_VERSION, style=f"bold {t.text}")
        hdr.append(" // ", style=t.border)
        hdr.append(self.model_name, style=f"bold {t.accent if is_cloud_model(self.model_name) else t.secondary}")
        sub = Text(f"● streaming · {elapsed:.1f}s · ~{est_tok} tok", style=f"dim {t.muted}")
        body = Markdown(self.buffer.strip() or "▌", code_theme="monokai")
        return Panel(
            body,
            title=hdr,
            title_align="left",
            subtitle=sub,
            subtitle_align="right",
            border_style=t.border,
            box=box.ROUNDED,
            padding=(1, 2),
        )

    def __enter__(self) -> "_StreamCard":
        self.ui.console.print()
        self._live = Live(
            self._build_panel(),
            console=self.ui.console,
            refresh_per_second=10,
            transient=False,
        )
        self._live.__enter__()
        return self

    def append(self, chunk: str) -> None:
        self.buffer += chunk
        if self._live is not None:
            self._live.update(self._build_panel())

    def finish_panel(self) -> None:
        if self._live is not None:
            t = self.ui.theme
            elapsed = time.monotonic() - self.start
            est_tok = max(0, (len(self.buffer) + 3) // 4)
            hdr = Text()
            hdr.append("◆ ", style=f"bold {t.primary}")
            hdr.append(DISPLAY_VERSION, style=f"bold {t.text}")
            hdr.append(" // ", style=t.border)
            hdr.append(self.model_name, style=f"bold {t.accent if is_cloud_model(self.model_name) else t.secondary}")
            sub = Text(f"{elapsed:.1f}s · ~{est_tok} tok · {now_clock()}", style=f"dim {t.muted}")
            self._live.update(
                Panel(
                    Markdown(self.buffer.strip() or "(empty)", code_theme="monokai"),
                    title=hdr,
                    title_align="left",
                    subtitle=sub,
                    subtitle_align="right",
                    border_style=t.border,
                    box=box.ROUNDED,
                    padding=(1, 2),
                )
            )

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._live is not None:
            self.finish_panel()
            self._live.__exit__(exc_type, exc_val, exc_tb)
            self._live = None
        self.ui.console.print()
