# cmd-localagent (V2.0)

Autonomous Windows CLI coding & execution agent powered by **Ollama** (local models) and **LiteLLM** (cloud APIs), featuring Aider-style Repo Map, multi-file `SEARCH/REPLACE` patching, editable/read-only context, Git auto-commit/undo, and test verification.

<img width="1272" height="477" alt="image" src="https://github.com/user-attachments/assets/b08cc1e7-3d44-49f8-a8d5-1f923243912e" />

## Features

- **Local + Cloud Models:** Ollama routing (`qwen3.5:9b`, `qwen2.5-coder:14b`, `dolphin-llama3:8b`) and Cloud APIs via `litellm` (`openai/`, `anthropic/`, `gemini/`, `openrouter/`).
- **Aider-style Editing:** Cached AST Repo Map, multi-file `SEARCH/REPLACE` blocks, `/add` / `/read` / `/drop` context.
- **Git & Verification:** `/diff`, `/commit`, `/undo`, `/autocommit`, and `/test` (`py_compile` + `pytest`/`unittest`).

## Install

```powershell
$src = "$env:USERPROFILE\local-agent-src"
if (Test-Path $src) { Remove-Item $src -Recurse -Force }
git clone https://github.com/angro-raja/cmd-localagent.git "$src"
powershell -ExecutionPolicy Bypass -File "$src\install.ps1"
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

### Cloud API Keys (Optional)

```powershell
$env:OPENAI_API_KEY = "sk-..."
$env:ANTHROPIC_API_KEY = "sk-ant-..."
$env:GEMINI_API_KEY = "AIza..."
$env:OPENROUTER_API_KEY = "sk-or-..."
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
/auto            Toggle auto model routing
/coder           Switch to coding model
/uncensored      Switch to fallback model
/model <name>    Switch model manually (local or cloud)
/prompt          Open multiline prompt window
/config          Show/update runtime config
/restart         Restart Ollama service
/clear           Clear context & screen
/exit            Exit
```
