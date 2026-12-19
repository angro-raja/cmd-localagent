# cmd-localagent (V2.0)

Autonomous Windows CLI coding & execution agent powered by **Ollama** (local models) and **LiteLLM** (cloud APIs), featuring Aider-style Repo Map, multi-file `SEARCH/REPLACE` patching, editable/read-only context, Git auto-commit/undo, large `/prompt` editor window, and test verification.

<img width="1330" height="477" alt="image" src="https://github.com/user-attachments/assets/76de0f7a-ce35-407f-b15a-45fa9e3601dc" />

## Features

- **Local + Cloud Models:** Ollama routing (`qwen3.5:9b`, `qwen2.5-coder:14b`, `dolphin-llama3:8b`) and Cloud APIs via `litellm` (`openai/`, `anthropic/`, `gemini/`, `openrouter/`).
- **Aider-style Editing:** Cached AST Repo Map, multi-file `SEARCH/REPLACE` blocks, `/add` / `/read` / `/drop` context.
- **Git & Verification:** `/diff`, `/commit`, `/undo`, `/autocommit`, and `/test` (`py_compile` + `pytest`/`unittest`).
- **Large Prompt Window:** `/prompt` opens a 1040x680 editor (`Ctrl+Enter` send, `Esc` cancel, `A+/A-` zoom, file load).

## Install (Repo + All Packages + Local Models + API Keys)

```powershell
$src = "$env:USERPROFILE\local-agent-src"
if (Test-Path $src) { Remove-Item $src -Recurse -Force }
git clone https://github.com/angro-raja/cmd-localagent.git "$src"
powershell -ExecutionPolicy Bypass -File "$src\install.ps1"

# Explicit package install (matches requirements.txt)
py -3 -m pip install --upgrade pip
py -3 -m pip install ollama litellm tree-sitter tree-sitter-language-pack prompt_toolkit rich

# Local Ollama models
ollama pull qwen3.5:9b
ollama pull qwen2.5-coder:14b
ollama pull dolphin-llama3:8b

# Verify installed models
ollama list

# Optional: Cloud API keys (set only providers you use)
$env:OPENAI_API_KEY = "sk-..."
$env:ANTHROPIC_API_KEY = "sk-ant-..."
$env:GEMINI_API_KEY = "AIza..."
$env:OPENROUTER_API_KEY = "sk-or-..."
```

### Persist API Keys for Future Sessions (Optional)

```powershell
[Environment]::SetEnvironmentVariable("OPENAI_API_KEY", "sk-...", "User")
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", "sk-ant-...", "User")
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "AIza...", "User")
[Environment]::SetEnvironmentVariable("OPENROUTER_API_KEY", "sk-or-...", "User")
```

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\local-agent\uninstall.ps1"
```

## Usage

```cmd
agent
ai
```

Switch models inside the agent:

```text
/model openai/gpt-4o
/model anthropic/claude-3-5-sonnet-20241022
/model gemini/gemini-2.5-pro
/model qwen2.5-coder:14b
```

## Commands

```text
/add <file>      Add editable file to context
/read <file>     Add read-only file to context
/drop <file>     Remove file from context
/files           Show context files
/map             Refresh & show repo map
/apply           Apply SEARCH/REPLACE blocks from last response
/diff            Show git diff
/commit [msg]    Manual git commit
/undo            Revert last commit
/autocommit      Toggle auto-commit
/test            Run py_compile + pytest/unittest
/prompt [text]   Open large multiline prompt window
/help            Show startup & command reference banners
/auto            Toggle auto model routing
/coder           Switch to coding model
/uncensored      Switch to fallback model
/heavy           Switch to heavy model
/model <name>    Switch model manually (local or cloud)
/memory          Consolidate persistent lessons
/clear           Clear context & screen
/exit            Exit
```
