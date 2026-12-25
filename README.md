# cli-localagent (V2.0)

Autonomous Windows CLI coding and execution agent powered by **Ollama** (local models) and **LiteLLM** (cloud APIs). Includes cached AST Repo Map, multi-file `SEARCH/REPLACE` patching, editable/read-only context management, Git auto-commit/diff/undo, Python syntax and test verification, dual startup banners, and a large `/prompt` editor window.

## Features

- **Hybrid Local + Cloud Routing:** Automatic or manual switching between Ollama models (`qwen3.5:9b`, `qwen2.5-coder:14b`, `dolphin-llama3:8b`, `gemini-4-hydrogen`) and cloud APIs via `litellm` (`openai/`, `anthropic/`, `gemini/`, `openrouter/`, `groq/`, `mistral/`, `deepseek/`, `xai/`, `azure/`, `bedrock/`).
- **Aider-Style Context & Editing:** Cached AST Repo Map (`.memory/repomap.json`), `/add` (editable), `/read` (read-only), `/drop`, `patch_file`, `write_file`, and multi-file `<<<<<<< SEARCH` / `=======` / `>>>>>>> REPLACE` blocks.
- **Git & Verification Loop:** Optional auto-commit after edits, `/diff`, `/commit`, `/undo` (`git revert --no-edit HEAD`), `/autocommit`, and `/test` (`py_compile` + `pytest`/`unittest`).
- **Persistent Lessons Memory:** Records compile errors and consolidates lessons into `.memory/memory.json` via `/memory`.
- **Dual Startup Banners & Large Prompt Window:** Minimalist top `╭─╮` status frame, second config/command cheat-sheet frame, and a `1040x680` Tkinter `/prompt` editor (`Ctrl+Enter` send, `Esc` cancel, `A+/A-` zoom, file loader, with Notepad++/Notepad fallback).
- **Workspace Safety:** Path-traversal protection inside `%USERPROFILE%\local-agent`, UTF-8 without BOM writes, hidden subprocess execution, and duplicate tool-call blocking.

## Install (Full: Repo + All Packages + Local Models)

```powershell
$src = "$env:USERPROFILE\local-agent-src"
if (Test-Path $src) { Remove-Item $src -Recurse -Force }
git clone https://github.com/angro-raja/cli-localagent.git "$src"
powershell -ExecutionPolicy Bypass -File "$src\install.ps1"

# All Python dependencies (matches requirements.txt)
py -3 -m pip install --upgrade pip
py -3 -m pip install ollama litellm tree-sitter tree-sitter-language-pack prompt_toolkit rich

# Local Ollama models
ollama pull qwen3.5:9b
ollama pull qwen2.5-coder:14b
ollama pull dolphin-llama3:8b

# Verify installed models and CLI wrappers
ollama list
where.exe agent ai
```

## Cloud APIs (Quick Setup)

1. Ensure `litellm` is installed (already included in the full install above).
2. Set only the key(s) you use (open a new CLI/PowerShell window after `setx`):

```powershell
setx OPENAI_API_KEY "sk-..."
setx ANTHROPIC_API_KEY "sk-ant-..."
setx GEMINI_API_KEY "AIza..."
setx OPENROUTER_API_KEY "sk-or-..."
```

3. Switch to a cloud model inside the agent:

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

## Usage

```text
agent
ai
agent "Fix the bug in calc.py and run tests"
```

## Commands

```text
/add <file>         Add editable file to context
/read <file>        Add read-only file to context
/drop <file>        Remove file from context
/files              List active editable and read-only files
/map                Force-rebuild and display AST Repo Map
/apply              Apply SEARCH/REPLACE blocks from last assistant reply
/diff               Show git diff --stat and patch output
/commit [msg]       Stage all changes and create a manual git commit
/undo               Revert HEAD with git revert --no-edit
/autocommit         Toggle automatic post-edit git commits
/test               Run py_compile across workspace + pytest/unittest
/prompt [text]      Open 1040x680 prompt editor (Ctrl+Enter send, Esc cancel, A+/A- zoom)
/help               Redraw startup status and command reference banners
/auto               Toggle automatic primary/coder model routing
/coder              Switch manually to CODER_MODEL
/uncensored         Switch manually to FALLBACK_MODEL
/heavy              Switch manually to HEAVY_MODEL
/model <name>       Switch manually to any Ollama tag or LiteLLM provider/model
/memory             Deduplicate and consolidate persistent lessons
/clear              Reset conversation context, clear screen, redraw banners
/exit               Exit CLI
```

## Internal Tools

- `repo_map`, `read_file`, `patch_file`, `write_file`, `apply_search_replace`, `search_in_files`, `run_tests`, `run_command`.

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\local-agent\uninstall.ps1"
```
