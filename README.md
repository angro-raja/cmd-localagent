# cli-localagent (V2.0)

**Autonomous Windows CLI coding and execution agent (`agent` / `ai`) powered by Ollama (local models) and LiteLLM (cloud APIs).**

Includes a cached AST Repo Map, multi-file `SEARCH/REPLACE` patching, editable/read-only context management, Git auto-commit/diff/undo, Python syntax and test verification, dual startup banners, and a large `/prompt` editor window.

---

## Install (One-Line PowerShell)

```powershell
irm https://raw.githubusercontent.com/angro-raja/cli-localagent/main/install.ps1 | iex
```

Downloads files to `%USERPROFILE%\local-agent`, installs Python dependencies from `requirements.txt`, and adds `agent` / `ai` to your User `PATH`. Open a new terminal window after installation.

### Optional: Pull Local Ollama Models

```powershell
ollama pull qwen3.5:9b
ollama pull qwen2.5-coder:14b
ollama pull dolphin-llama3:8b
```

### Uninstall (One-Line PowerShell)

```powershell
irm https://raw.githubusercontent.com/angro-raja/cli-localagent/main/uninstall.ps1 | iex
```

Removes `%USERPROFILE%\local-agent` and cleans up your User `PATH` entry.

---

## Features

- **Hybrid Local + Cloud Routing** — Automatic or manual switching between local Ollama models (`qwen3.5:9b`, `qwen2.5-coder:14b`, `dolphin-llama3:8b`, `gemini-4-hydrogen`) and cloud APIs via `litellm` (`openai/`, `anthropic/`, `gemini/`, `openrouter/`, `groq/`, `mistral/`, `deepseek/`, `xai/`, `azure/`, `bedrock/`).
- **Aider-Style Context & Editing** — Cached AST Repo Map (`.memory/repomap.json`), `/add` (editable), `/read` (read-only), `/drop`, `patch_file`, `write_file`, and multi-file `<<<<<<< SEARCH` / `=======` / `>>>>>>> REPLACE` blocks.
- **Git & Verification Loop** — Optional auto-commit after edits, `/diff`, `/commit`, `/undo` (`git revert --no-edit HEAD`), `/autocommit`, and `/test` (`py_compile` + `pytest`/`unittest`).
- **Persistent Lessons Memory** — Records compile errors and consolidates lessons into `.memory/memory.json` via `/memory`.
- **Dual Startup Banners & Prompt Editor** — Minimalist status frame, command cheat-sheet frame, and a `1040×680` Tkinter `/prompt` editor (`Ctrl+Enter` send, `Esc` cancel, `A+/A-` zoom, file loader, with Notepad++/Notepad fallback).
- **Workspace Safety** — Path-traversal protection inside `%USERPROFILE%\local-agent`, UTF-8 without BOM writes, hidden subprocess execution, and duplicate tool-call blocking.

---

## Usage

```powershell
agent
ai
agent "Fix the bug in calc.py and run tests"
```

### Slash Commands

| Command | Description |
| --- | --- |
| `/add <file>` | Add editable file to context |
| `/read <file>` | Add read-only file to context |
| `/drop <file>` | Remove file from context |
| `/files` | List active editable and read-only files |
| `/map` | Force-rebuild and display AST Repo Map |
| `/apply` | Apply `SEARCH/REPLACE` blocks from last assistant reply |
| `/diff` | Show `git diff --stat` and patch output |
| `/commit [msg]` | Stage all changes and create a manual git commit |
| `/undo` | Revert `HEAD` with `git revert --no-edit` |
| `/autocommit` | Toggle automatic post-edit git commits |
| `/test` | Run `py_compile` across workspace + `pytest`/`unittest` |
| `/prompt [text]` | Open `1040×680` prompt editor (`Ctrl+Enter` send, `Esc` cancel, `A+/A-` zoom) |
| `/help` | Redraw startup status and command reference banners |
| `/auto` | Toggle automatic primary/coder model routing |
| `/coder` | Switch manually to `CODER_MODEL` |
| `/uncensored` | Switch manually to `FALLBACK_MODEL` |
| `/heavy` | Switch manually to `HEAVY_MODEL` |
| `/model <name>` | Switch manually to any Ollama tag or LiteLLM `provider/model` |
| `/memory` | Deduplicate and consolidate persistent lessons |
| `/clear` | Reset conversation context, clear screen, redraw banners |
| `/exit` | Exit CLI |

---

## Cloud APIs (Optional)

Set only the API key(s) you use (open a new terminal after `setx`):

```powershell
setx OPENAI_API_KEY "sk-..."
setx ANTHROPIC_API_KEY "sk-ant-..."
setx GEMINI_API_KEY "AIza..."
setx OPENROUTER_API_KEY "sk-or-..."
```

Then switch models inside the agent:

```text
/model openai/gpt-4o
/model anthropic/claude-sonnet-4-5
/model gemini/gemini-2.5-flash
/model openrouter/auto
```

## Environment Variables (Optional)

```powershell
$env:LOCAL_AGENT_PRIMARY_MODEL = "qwen3.5:9b"
$env:LOCAL_AGENT_CODER_MODEL = "qwen2.5-coder:14b"
$env:LOCAL_AGENT_FALLBACK_MODEL = "dolphin-llama3:8b"
$env:LOCAL_AGENT_HEAVY_MODEL = "gemini-4-hydrogen"
$env:LOCAL_AGENT_AUTOCOMMIT = "1"   # 0 to disable automatic commits
```

## Internal Tools

`repo_map`, `read_file`, `patch_file`, `write_file`, `apply_search_replace`, `search_in_files`, `run_tests`, `run_command`.
