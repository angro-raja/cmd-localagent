# cmd-localagent (V2.0)

Windows CLI agent for **Ollama** (local) and **LiteLLM** (cloud APIs), with Repo Map, `SEARCH/REPLACE`, Git undo/commit, and a large `/prompt` editor.

## Quick Install

```powershell
git clone https://github.com/angro-raja/cmd-localagent.git "$env:USERPROFILE\local-agent-src"
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\local-agent-src\install.ps1"
```

## Cloud APIs (Optional)

1. Install LiteLLM:
```powershell
py -3 -m pip install -U litellm
```

2. Set key(s) you use:
```powershell
setx OPENAI_API_KEY "sk-..."          # or ANTHROPIC_API_KEY / GEMINI_API_KEY / OPENROUTER_API_KEY
```

3. Switch model inside agent (restart CMD after `setx`):
```text
/model openai/gpt-4o
/model anthropic/claude-sonnet-4-5
/model gemini/gemini-2.5-flash
/model openrouter/auto
```

## Local Models (Optional)

```powershell
ollama pull qwen2.5-coder:14b
ollama pull dolphin-llama3:8b
```

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\local-agent\uninstall.ps1"
```

## Key Commands

```text
/prompt [text]   Large editor (Ctrl+Enter send, Esc cancel, A+/A- zoom)
/help            Show banners & command list
/add /read /drop /files /map
/apply /diff /commit /undo /autocommit /test
/auto /coder /uncensored /heavy /model /memory /clear /exit
```
