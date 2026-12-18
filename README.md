> **Note:** Might contain a lot of bugs, where the models stall. Important system files will always ask for permission.

# cmd-localagent

**LOCAL AGENT V1.0** is a local, terminal-first AI coding and system execution agent for Windows (`agent` / `ai`), powered by **Ollama** with automatic model routing, native tool calling, sandboxed workspace file operations, persistent memory, and live command progress tracking.

---

## Install (PowerShell)

Clone the repository and run the installer:

```powershell
git clone [https://github.com/angro-raja/cmd-localagent.git](https://github.com/angro-raja/cmd-localagent.git) "$env:TEMP\cmd-localagent"
powershell -ExecutionPolicy Bypass -File "$env:TEMP\cmd-localagent\install.ps1"
```

Or download and run `install.ps1` directly:

```powershell
$base = "[https://raw.githubusercontent.com/angro-raja/cmd-localagent/main](https://raw.githubusercontent.com/angro-raja/cmd-localagent/main)"
Invoke-WebRequest -Uri "$base/install.ps1" -OutFile "$env:TEMP\install.ps1" -UseBasicParsing
powershell -ExecutionPolicy Bypass -File "$env:TEMP\install.ps1"
```

Open a new **CMD** or **PowerShell** window after installation and launch with:

```cmd
agent
```
or
```cmd
ai
```

---

## Uninstall (PowerShell)

```powershell
$base = "[https://raw.githubusercontent.com/angro-raja/cmd-localagent/main](https://raw.githubusercontent.com/angro-raja/cmd-localagent/main)"
Invoke-WebRequest -Uri "$base/uninstall.ps1" -OutFile "$env:TEMP\uninstall.ps1" -UseBasicParsing
powershell -ExecutionPolicy Bypass -File "$env:TEMP\uninstall.ps1"
```

---

## Install LLMs (PowerShell)

Install Ollama and pull all three local models used by `agent.py`:

```powershell
winget install -e --id Ollama.Ollama
ollama pull qwen3.5:9b
ollama pull qwen2.5-coder:14b
ollama pull dolphin-llama3:8b
```

### Model Roles & Automatic Routing

| Role | Model | Trigger | Description |
| :--- | :--- | :--- | :--- |
| **Primary** | `qwen3.5:9b` | Default | General reasoning, planning, file inspection, and everyday CLI tasks. |
| **Coding** | `qwen2.5-coder:14b` | Automatic on coding prompts or `/coder` | Specialized code generation, refactoring, debugging, and patch writing. Automatically selected when prompts mention code/scripts, file extensions (`.py`, `.js`, `.ps1`, `.bat`, etc.), errors, tracebacks, or fenced code blocks. |
| **Uncensored / Fallback** | `dolphin-llama3:8b` | Automatic on refusal or `/uncensored` | Uncensored fallback model. Automatically takes over if the active model refuses a request. |
| **Heavy Alias** | `gemini-4-hydrogen` | Manual `/heavy` | Placeholder/custom alias for heavier external or custom models (override via `HEAVY_MODEL` or `/model <name>`). |

---

## Core Functionality

- **Automatic Model Routing:** Dynamically switches between `qwen3.5:9b` (general), `qwen2.5-coder:14b` (coding), and `dolphin-llama3:8b` (uncensored fallback) based on prompt intent or model refusal. Toggle anytime with `/auto`.
- **Important File Confirmation (`y/n`):** Prompts for explicit `y/n` confirmation before patching, overwriting, creating, or deleting important or core files (such as `agent.py`, `agent.bat`, `ai.bat`, scripts, configs, or `.memory` / `.git` files).
- **Autonomous Tool Calling Loop:** Executes multi-step workflows (up to `12` steps per turn by default) with inline JSON tool-call recovery, loop/duplicate-call blocking, and stall detection (`35s` threshold).
- **Sandboxed Workspace (`~/local-agent`):** All file operations are restricted inside `%USERPROFILE%\local-agent`:
  - `workspace_tree` — directory listing (skips `.git`, `__pycache__`, `node_modules`, `.venv`, `.tmp`, `.memory`)
  - `search_in_files` — case-insensitive text search across workspace files (up to 25 matches, skips binaries and files >200 KB)
  - `read_file` — read text files up to 24,000 chars
  - `write_file` / `patch_file` — write or surgically patch files (UTF-8 without BOM), automatically runs `py_compile` verification on `.py` files, and auto-generates a root `<name>.bat` launcher for new CLI tools
  - `delete_file` — delete files or folders (core files like `agent.py`, `agent.bat`, `ai.bat` are protected)
- **Command Runner & Safety Guardrails:**
  - `run_command` — runs commands with live progress UI (phase, progress bar, byte/line counters, idle timer) and automatic elevation prompt for system paths/commands (`C:\Windows`, `reg add`, `sc config`, etc.)
  - `run_smoke_check` — lightweight verification runner for read-only / `--help` / `--version` checks
  - Blocks destructive/power commands (`shutdown`, `restart-computer`, `diskpart`, `bcdedit`, `reg delete`, `format`, `docker system prune`, etc.)
- **Persistent Memory (`.memory/memory.json`):** Automatically records and consolidates lessons from compile errors and command failures (up to 60 lessons) so the agent avoids repeating past mistakes.
- **Multiline Prompt Editor (`/prompt`):** Opens a dark-themed Tkinter GUI editor (`Ctrl+Enter` to send, `Esc` to cancel) with Notepad fallback.
- **Optional Editor Integration:** Set `LOCAL_AGENT_OPEN_EDITOR=1` to automatically open written files in Notepad++ (disabled by default for uninterrupted CLI runs).

---

## Interactive Slash Commands

| Command | Description |
| :--- | :--- |
| `/auto` | Toggle automatic routing between Primary and Coding models |
| `/coder` | Switch active model to `CODER_MODEL` (`qwen2.5-coder:14b`) |
| `/uncensored` | Switch active model to `FALLBACK_MODEL` (`dolphin-llama3:8b`) |
| `/heavy` | Switch active model to `HEAVY_MODEL` |
| `/model <name>` | Switch to any locally available Ollama model |
| `/prompt` | Open multiline GUI prompt editor |
| `/help` | Show compact command list |
| `/help+` | Show active models, workspace path, and runtime limits |
| `/config` | View current runtime settings |
| `/config <k>=<v>` | Live-update settings (`ctx`, `maxout`, `keep`, `steps`, `timeout`, `stall`) |
| `/restart` | Restart Ollama (`ollama serve`) and warm up the active model |
| `/plan` | Show current task plan (if set via `set_plan`) |
| `/tree` | Display workspace directory tree |
| `/memory` | Consolidate and display count of recorded lessons |
| `/compact` | Compact conversation history to the latest 10 messages |
| `/clear` | Clear terminal screen, task plan, and conversation context |
| `/exit` | Exit LOCAL AGENT V1.0 cleanly |

---

## Usage Examples

### 1. Start interactive session
```cmd
agent
```
or using the alias:
```cmd
ai
```

### 2. Automatic coding model switch (one-shot from CMD)
```cmd
agent "Create a Python CLI script that checks disk free space and prints a summary"
```
Detects the coding task, switches automatically to `qwen2.5-coder:14b`, writes the `.py` file inside `%USERPROFILE%\local-agent`, runs `py_compile`, and scaffolds a matching `.bat` launcher.

### 3. General task on Primary model
Inside the `YOU »` prompt:
```text
List the files in the workspace and summarize what each tool does.
```
Runs on `qwen3.5:9b`.

### 4. Tune runtime limits on the fly
```text
/config ctx=8192 maxout=2048 steps=16 timeout=30 stall=45 keep=20m
```

### 5. Manual model override
```text
/coder
/uncensored
/auto
```

### 6. Open multiline editor for large prompts / logs
```text
/prompt
```