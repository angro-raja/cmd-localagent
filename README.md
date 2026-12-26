<div align="center">

# ◆ LOCAL AGENT (cli-localagent) **V3.0**

**Autonomous Local & Cloud CLI Coding Agent (`agent` / `ai`) powered by Ollama, LiteLLM, Tree-Sitter, Rich, and prompt_toolkit.**

![Version](https://img.shields.io/badge/version-3.0.0-ef4444?style=flat-square)
![Python](https://img.shields.io/badge/python-3.10%2B-38bdf8?style=flat-square)
![Platform](https://img.shields.io/badge/platform-Windows%20CLI-10b981?style=flat-square)
![Backends](https://img.shields.io/badge/LLM-Ollama%20%2B%20LiteLLM-f59e0b?style=flat-square)
![AST](https://img.shields.io/badge/AST-Tree--Sitter%20%2B%20Python-a78bfa?style=flat-square)

<br>

<img src="docs/screenshots/dashboard-crimson.png" alt="Local Agent V3.0 Crimson Dashboard" width="100%">

</div>

---

## Table of Contents

- [What's New in V3.0](#-whats-new-in-v30)
- [Screenshots](#-screenshots)
- [System Requirements (Hardware & Models)](#-system-requirements-hardware--models)
- [Quick Install (One-Line PowerShell)](#-quick-install-one-line-powershell)
- [Optional: Pull Local Ollama Models](#-optional-pull-local-ollama-models)
- [Cloud API Setup (LiteLLM)](#-cloud-api-setup-litellm)
- [CLI Usage & Flags](#-cli-usage--flags)
- [Slash Command Reference](#-slash-command-reference)
- [Interactive Features (`@file`, Autocomplete, Themes, `/prompt`)](#-interactive-features)
- [Internal Agent Tools (11 Tools)](#-internal-agent-tools)
- [Architecture & Project Layout](#-architecture--project-layout)
- [Configuration & Environment Variables](#-configuration--environment-variables)
- [Safety Guardrails & Verification](#-safety-guardrails--verification)
- [Running Automated Tests](#-running-automated-tests)
- [Troubleshooting](#-troubleshooting)
- [Uninstall](#-uninstall)

---

## 🚀 What's New in V3.0

V3.0 is a **complete modular rewrite** of the monolithic V2.0 `agent.py` script into the `localagent/` package, unlocking `rich`, `prompt_toolkit`, and `tree-sitter` that were previously unused:

| Feature | V2.0 | V3.0 |
| --- | --- | --- |
| **Architecture** | Single 1,281-line `agent.py` | Clean modular `localagent/` package (8 focused modules) |
| **Terminal UI** | Raw ANSI strings | **Rich** panels, Markdown, syntax highlighting, tables, trees & diffs |
| **Interactive Prompt** | Basic `input()` | **prompt_toolkit** with slash/file/model autocomplete, persistent history & live bottom toolbar |
| **Streaming** | Non-streaming wait | **Live token streaming** inside Rich Markdown panels (`--no-stream` / `/stream`) |
| **Startup Time** | Slow (~6–8s importing `litellm`) | **Fast (<1s)** with lazy `litellm` loading |
| **AST Repo Map** | Python `ast` only | **Multi-language Tree-Sitter + Python AST** (PY, JS/TS, TSX, Go, Rust, C/C++, Java, C#, Ruby, PHP) |
| **Workspace** | Locked to `~/local-agent` | **Works in any project folder** (`--cwd` or current dir, plus `/cd`) |
| **Themes** | Fixed crimson | **5 built-in themes:** `crimson`, `cyber`, `emerald`, `amber`, `nord` |
| **Sessions** | Single volatile session | **Save / load / list / delete** named sessions (`/save`, `/load`, `/sessions`) |
| **Diagnostics** | None | Built-in `/doctor` & `agent --doctor` health checks |
| **Inline Context** | Manual `/add` only | **`@file` fuzzy attach** right inside your prompt |
| **Test Runner** | Python only | Auto-detects **pytest, unittest, npm test, go test, cargo test** |
| **Patching** | Exact match only | Exact match **+ whitespace/CRLF fuzzy fallback** + line-ranged `read_file` |
| **Routing Fix** | Substring match (`api` matched `capital`) | **Regex word-boundary routing** (`\b`) prevents false positives |
| **Test Suite** | None | Automated unit tests in `tests/test_v3.py` |

---

## 📸 Screenshots

### Autonomous Coding Session (Tool Cards + Syntax-Highlighted Response)
Shows `@file` attach, automatic primary → coder model routing, `read_file` (line-ranged), `patch_file`, `run_tests`, and Rich Markdown response rendering with elapsed time and token estimate.

<img src="docs/screenshots/agent-session.png" alt="Autonomous Coding Session" width="100%">

### Multi-Theme Support (`cyber` & `emerald`)
Switch instantly with `/theme <name>` or launch with `agent --theme cyber`. Also includes `crimson` (default), `amber`, and `nord`.

<img src="docs/screenshots/themes-preview.png" alt="Themes Preview — Cyber and Emerald" width="100%">

### Colorized Git Diff & Multi-Language AST Repo Map
Inspect uncommitted changes with `/diff` and explore your codebase symbols via Tree-Sitter + Python AST with `/map`.

<img src="docs/screenshots/diff-and-map.png" alt="Git Diff and Tree-Sitter AST Repo Map" width="100%">

### System Diagnostics (`/doctor`) & Model Discovery (`/models`)
Verify Ollama connectivity, installed local models, LiteLLM, Tree-Sitter, `prompt_toolkit`, Git status, and cloud API keys in one glance.

<img src="docs/screenshots/doctor-and-models.png" alt="System Doctor and Available Models" width="100%">

---

## 💻 System Requirements (Hardware & Models)

### Software Requirements
- **OS:** Windows 10 / 11 (64-bit) with PowerShell 5.1+
- **Python:** 3.10+ (**3.12 recommended**)
- **Git:** Recommended (for `/diff`, `/commit`, `/undo`, and auto-commit)
- **Ollama:** Required only for **local** models (not needed for Cloud API mode)

### Per-Model Hardware Requirements (Q4 Quantized Defaults)

| Model | Role | Disk Space | GPU VRAM (Fast) | System RAM (CPU / Hybrid) |
| --- | --- | --- | --- | --- |
| `qwen3.5:9b` | Primary / general model | ~6.0 GB | **8 GB+** | 16 GB+ |
| `qwen2.5-coder:14b` | Auto-routed coding model | ~9.0 GB | **12 GB+** | 24 GB+ (16 GB min) |
| `dolphin-llama3:8b` | Fallback / uncensored model | ~4.7 GB | **6–8 GB+** | 12–16 GB+ |
| Cloud APIs (`litellm`) | Optional cloud mode (`openai/`, `anthropic/`, `gemini/`, `deepseek/`, etc.) | < 200 MB | None | 4 GB+ |

### Recommended PC Specs

| Tier | Use Case | Specs |
| --- | --- | --- |
| **Cloud-Only** | Using OpenAI / Claude / Gemini / OpenRouter via LiteLLM | Any modern Windows PC, 4 GB+ RAM, internet + API key |
| **Entry Local** | Running `qwen3.5:9b` & `dolphin-llama3:8b` smoothly | 16 GB RAM, 8 GB VRAM GPU (e.g. RTX 3060/4060), ~15 GB free SSD |
| **Recommended Local** | Full V3.0 stack including `qwen2.5-coder:14b` (`num_ctx=8192`) | 32 GB RAM, 12–16 GB VRAM GPU (e.g. RTX 3060 12GB / 4070 / 4080), ~25 GB free SSD |

> **Tip:** On lower-VRAM machines, you can override the coder model with a lighter tag via `$env:LOCAL_AGENT_CODER_MODEL = "qwen2.5-coder:7b"` (~4.7 GB, runs great on 6–8 GB VRAM) or switch to cloud mode with `/model gemini/gemini-2.5-flash`.

---

## ⚡ Quick Install (One-Line PowerShell)

### Prerequisites (Direct PowerShell Commands)

If any requirement is missing on your machine, install it directly via PowerShell:

```powershell
# Python 3.12 (required)
winget install --id Python.Python.3.12 -e --source winget

# Git (recommended for /diff, /commit, /undo, auto-commit)
winget install --id Git.Git -e --source winget

# Ollama (required for local models)
winget install --id Ollama.Ollama -e --source winget
```

### Install `cli-localagent` V3.0

```powershell
irm https://raw.githubusercontent.com/angro-raja/cli-localagent/main/install.ps1 | iex
```

This downloads `agent.py`, `localagent/`, launchers (`agent.bat`, `ai.bat`), and `requirements.txt` to `%USERPROFILE%\local-agent`, automatically locates your **real Python 3** (ignoring the Windows Store `python` stub and adding Python + `Scripts` to User `PATH` if missing), installs all Python dependencies, verifies every import, and adds `%USERPROFILE%\local-agent` to your User `PATH`.

### Manual Python Requirements Install (PowerShell)

```powershell
python -m pip install --upgrade pip
python -m pip install ollama litellm tree-sitter tree-sitter-language-pack prompt_toolkit rich
```

Open a new terminal window after installation and run:

```powershell
agent --doctor
agent
```

> **Note:** Both `agent` and `ai` launch the exact same CLI.

### Manual Install (Git Clone)

```powershell
git clone https://github.com/angro-raja/cli-localagent.git
cd cli-localagent
pip install -r requirements.txt
python agent.py
```

---

## 🧠 Optional: Pull Local Ollama Models

Make sure [Ollama](https://ollama.com/) is installed and running, then pull the default routing models (or any other Ollama tags):

```powershell
ollama pull qwen3.5:9b          # Default primary / general model
ollama pull qwen2.5-coder:14b   # Auto-routed coding model
ollama pull dolphin-llama3:8b   # Fallback / uncensored model
```

You can switch to any installed Ollama model anytime using `/model <tag>` or view all detected models with `/models`.

---

## ☁️ Cloud API Setup (LiteLLM)

Set only the API key(s) for the provider(s) you want to use (open a new terminal after `setx`):

```powershell
setx OPENAI_API_KEY "sk-..."
setx ANTHROPIC_API_KEY "sk-ant-..."
setx GEMINI_API_KEY "AIza..."
setx OPENROUTER_API_KEY "sk-or-..."
setx DEEPSEEK_API_KEY "sk-..."
setx GROQ_API_KEY "gsk_..."
```

Then switch models inside the agent (or via `--model`):

```text
/model openai/gpt-4o
/model openai/gpt-4.1
/model anthropic/claude-sonnet-4-5
/model gemini/gemini-2.5-flash
/model deepseek/deepseek-chat
/model openrouter/auto
/model groq/llama-3.3-70b-versatile
```

> **Tip:** `litellm` is **lazy-loaded**, so local Ollama users experience zero startup overhead.

---

## 💻 CLI Usage & Flags

```powershell
# Start interactive session in the current project folder
agent

# Alias
ai

# One-shot task execution
agent "Fix the bug in calc.py and run tests"

# Launch with specific model, workspace, and theme
agent --cwd C:\projects\my-app --model qwen2.5-coder:14b --theme cyber

# Run diagnostics and exit
agent --doctor
```

| Flag | Description |
| --- | --- |
| `prompt` | Optional one-shot prompt to execute non-interactively and exit |
| `-m, --model <name>` | Override active model (Ollama tag or LiteLLM `provider/model`) |
| `-C, --cwd <path>` | Explicitly set workspace directory |
| `--theme <name>` | UI theme: `crimson`, `cyber`, `emerald`, `amber`, `nord` |
| `--no-auto` | Disable automatic primary → coder routing |
| `--no-autocommit` | Disable automatic post-edit git commits |
| `--no-stream` | Disable live token streaming |
| `--doctor` | Print system diagnostics table and exit |
| `-v, --version` | Print version (`LOCAL AGENT V3.0 (3.0.0)`) and exit |

---

## ⌨️ Slash Command Reference

### Context & Exploration

| Command | Description |
| --- | --- |
| `/add [file]` | Add editable file to context (opens file picker if omitted) |
| `/read <file>` | Add read-only reference file to context |
| `/drop [file]` | Remove file from context (or clear all if omitted) |
| `/files` | Display active editable & read-only context files table |
| `/tree` | Render workspace directory tree (ignores `.git`, `node_modules`, etc.) |
| `/map` | Force-rebuild and display multi-language AST Repo Map |
| `/grep <query>` | Case-insensitive substring or regex search across workspace |
| `/cd <path>` | Switch active workspace directory on the fly |

### Code, Git & Execution

| Command | Description |
| --- | --- |
| `/apply` | Apply `<<<<<<< SEARCH` / `=======` / `>>>>>>> REPLACE` blocks from last reply |
| `/diff` | Display colorized `git diff --stat` and unified patch |
| `/commit [msg]` | Stage all changes and create a manual git commit |
| `/undo` | Safely revert `HEAD` via `git revert --no-edit HEAD` |
| `/autocommit` | Toggle automatic post-edit git commits |
| `/test` | Run `py_compile` + auto-detected runner (`pytest`/`unittest`/`npm`/`go`/`cargo`) |
| `/run <cmd>` | Execute a shell command inside workspace (with safety filters) |
| `/prompt [text]` | Open the large `1040×680` Tkinter prompt editor (`Ctrl+Enter` send, `Esc` cancel) |

### Models, Sessions & System

| Command | Description |
| --- | --- |
| `/models` | List installed local Ollama tags and popular LiteLLM cloud models |
| `/model <name>` | Switch manually to any Ollama tag or LiteLLM `provider/model` |
| `/auto` | Toggle automatic primary/coder routing |
| `/coder` | Switch manually to `coder_model` (`qwen2.5-coder:14b`) |
| `/uncensored` | Switch manually to `fallback_model` (`dolphin-llama3:8b`) |
| `/heavy` | Switch manually to `heavy_model` (`gemini-4-hydrogen`) |
| `/stream` | Toggle live Markdown token streaming |
| `/save [name]` | Save current conversation & context files to `~/.localagent/sessions/` |
| `/load <name>` | Restore a saved conversation session |
| `/sessions` | List all saved sessions |
| `/delsession <name>` | Delete a saved session |
| `/memory` | View & deduplicate persistent lessons in `.memory/memory.json` |
| `/theme [name]` | Switch UI theme (`crimson`, `cyber`, `emerald`, `amber`, `nord`) |
| `/config` | View active configuration values and config file path |
| `/status` | Show live model, git, context, token & memory metrics |
| `/doctor` | Run system health diagnostics |
| `/help` | Redraw startup dashboard and command matrix |
| `/clear` | Reset conversation, clear screen, redraw dashboard |
| `/exit` | Exit Local Agent V3.0 (`exit` / `/quit` also work) |

---

## ✨ Interactive Features

- **Smart Autocomplete** — Start typing `/` to browse all commands with descriptions, `/model ` for installed Ollama + cloud models, `/theme ` for themes, `/add ` for workspace files, or **`@`** anywhere in your message to fuzzy-attach a file directly into read-only context.
- **Live Bottom Status Bar** — Always visible in interactive mode:
  `qwen3.5:9b [LOCAL/AUTO]  git:main  ctx:3  ~1420 tok  autocommit:ON  theme:crimson`
- **Persistent Input History** — Stored in `~/.localagent/history.txt` with inline gray autosuggestions from previous commands.
- **Tkinter Prompt Editor (`/prompt`)** — Ideal for long multi-paragraph specs: `1040×680` dark UI, `Ctrl+Enter` to send, `Esc` to cancel, `A+/A-` font zoom, and Load File button (falls back to Notepad++/Notepad automatically if Tkinter is unavailable).

---

## 🛠️ Internal Agent Tools

When running with tool-capable local models, the agent can invoke **11 built-in tools** (with SHA-1 duplicate-call blocking):

| Tool | Purpose |
| --- | --- |
| `repo_map` | Build or refresh the multi-language Tree-Sitter + Python AST repository map |
| `list_files` | List directory entries inside the workspace |
| `read_file` | Read files with optional 1-indexed `start_line` / `end_line` range |
| `write_file` | Write UTF-8 (no BOM) files, auto-check Python syntax, auto-commit |
| `patch_file` | Exact snippet replace with CRLF/trailing-whitespace fuzzy fallback |
| `apply_search_replace` | Apply multi-file `<<<<<<< SEARCH` / `=======` / `>>>>>>> REPLACE` blocks |
| `search_in_files` | Fast regex or case-insensitive substring search across workspace |
| `git_status` | Inspect current branch and uncommitted file count |
| `git_diff` | Return `git diff --stat` and patch text |
| `run_tests` | Run Python `py_compile` + detected test runner (`pytest`/`unittest`/`npm`/`go`/`cargo`) |
| `run_command` | Execute hidden shell commands with timeout and safety blocklist |

---

## 🏗️ Architecture & Project Layout

```mermaid
flowchart LR
    CLI["agent.py / agent.bat / ai.bat"] --> Agent["localagent/agent.py\n(CLI & REPL Orchestrator)"]
    Agent --> UI["localagent/ui.py\n(Rich + prompt_toolkit)"]
    Agent --> LLM["localagent/llm.py\n(Ollama + Lazy LiteLLM)"]
    Agent --> Tools["localagent/tools.py\n(11 Safe Tools)"]
    Agent --> Config["localagent/config.py\n(Settings & 5 Themes)"]
    Tools --> RepoMap["localagent/repomap.py\n(Tree-Sitter + AST)"]
    Tools --> Git["localagent/git_ops.py\n(Diff, Commit, Undo)"]
    Agent --> Memory["localagent/memory.py\n(Lessons & Sessions)"]
```

```text
cli-localagent/
├── agent.py                  # Thin launcher entry point
├── agent.bat / ai.bat        # Windows PATH command shims
├── install.ps1               # One-line PowerShell installer
├── uninstall.ps1             # Clean PowerShell uninstaller (-PurgeState optional)
├── requirements.txt          # Python dependencies
├── localagent/
│   ├── __init__.py           # Version constants (3.0.0)
│   ├── config.py             # Config persistence, themes, workspace & path safety
│   ├── ui.py                 # Rich panels, streaming Markdown, diffs, prompt_toolkit
│   ├── llm.py                # Ollama health/chat/stream + lazy LiteLLM client
│   ├── repomap.py            # Multi-language Tree-Sitter + Python AST repo map
│   ├── tools.py              # File I/O, fuzzy patch, S/R blocks, search, tests, shell
│   ├── git_ops.py            # Branch, status, diff, auto-commit, manual commit, undo
│   ├── memory.py             # Persistent lessons, consolidation, sessions, tokens
│   └── agent.py              # Main REPL loop, slash commands, CLI argparse, /prompt GUI
├── tests/
│   └── test_v3.py            # Automated unittest suite
└── docs/
    └── screenshots/          # Real rendered UI screenshots
```

---

## ⚙️ Configuration & Environment Variables

Persistent configuration is stored at `~/.localagent/config.json` (inspect with `/config`). Any environment variable below overrides the saved value for the current shell:

```powershell
$env:LOCAL_AGENT_PRIMARY_MODEL  = "qwen3.5:9b"
$env:LOCAL_AGENT_CODER_MODEL    = "qwen2.5-coder:14b"
$env:LOCAL_AGENT_FALLBACK_MODEL = "dolphin-llama3:8b"
$env:LOCAL_AGENT_HEAVY_MODEL    = "gemini-4-hydrogen"
$env:LOCAL_AGENT_THEME          = "crimson"   # crimson | cyber | emerald | amber | nord
$env:LOCAL_AGENT_AUTOCOMMIT     = "1"         # 0 to disable
$env:LOCAL_AGENT_AUTO_ROUTE     = "1"         # 0 to disable
$env:LOCAL_AGENT_STREAM         = "1"         # 0 to disable
$env:LOCAL_AGENT_WORKSPACE      = "C:\path\to\project"
```

---

## 🛡️ Safety Guardrails & Verification

- **Strict Path Sandboxing** — All file reads, writes, patches, and searches are validated by `safe_resolve_path()` to stay inside the active workspace (blocks `..` traversal and external absolute paths).
- **Destructive Command Blocking** — Commands matching `format `, `shutdown`, `restart-computer`, `diskpart`, `bcdedit`, `reg delete`, `docker system prune`, `rm -rf /`, etc. are blocked before execution.
- **UTF-8 (No BOM) Writes** — Preserves `\r\n` for `.bat` files and `\n` for all other source files.
- **Automatic Syntax Verification** — Every edited `.py` file is automatically verified via `py_compile`, and any syntax error is recorded into persistent memory so the agent avoids repeating it.
- **Git Checkpoints & Safe Undo** — Automatic commits after edits (toggleable with `/autocommit`) and non-destructive rollback via `/undo` (`git revert --no-edit HEAD`).
- **Duplicate Tool-Call Guard** — Identical tool invocations within a single turn are deduplicated via SHA-1 hashing to prevent infinite loops.

---

## 🧪 Running Automated Tests

```powershell
python -m unittest discover -s tests -v
```

Covers config & theme integrity, cloud/coding detection (including word-boundary regexes), path-traversal sandboxing, command blocking, multi-language Tree-Sitter + Python AST repo mapping, file read/write/patch/`SEARCH/REPLACE`, search, persistent memory consolidation, session save/load/delete, CLI argument parsing, and slash command routing.

---

## 🔧 Troubleshooting

- **`agent` is not recognized:** Open a new terminal after installing so the updated User `PATH` loads, or re-run the one-line installer.
- **Ollama shows `unreachable` in `--doctor`:** Start the Ollama desktop app or run `ollama serve` in another terminal, then verify with `ollama list`.
- **Cloud model error `litellm is not installed`:** Run `pip install -r %USERPROFILE%\local-agent\requirements.txt`.
- **PowerShell `py` not found:** Install Python 3.10+ from python.org (with *Add Python to PATH* checked) and re-run the installer.

---

## 🗑️ Uninstall

```powershell
irm https://raw.githubusercontent.com/angro-raja/cli-localagent/main/uninstall.ps1 | iex
```

To also remove saved config, history, and sessions in `%USERPROFILE%\.localagent`:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/angro-raja/cli-localagent/main/uninstall.ps1))) -PurgeState
```

---

<div align="center">
  Built for fast, safe, beautiful local-first coding in the terminal · <b>LOCAL AGENT V3.0</b>
</div>
