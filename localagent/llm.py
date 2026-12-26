"""Unified LLM client for Local Agent V3.0 (Ollama local + LiteLLM cloud with streaming)."""

from __future__ import annotations

import importlib.util
from types import SimpleNamespace
from typing import Any, Callable

from .config import AgentConfig, is_cloud_model

try:
    import ollama as _ollama_mod
    from ollama import chat as _ollama_chat
    OLLAMA_AVAILABLE = True
except Exception:
    _ollama_mod = None
    _ollama_chat = None
    OLLAMA_AVAILABLE = False

LITELLM_AVAILABLE = importlib.util.find_spec("litellm") is not None
_litellm_mod: Any = None


def _get_litellm() -> Any:
    global _litellm_mod
    if _litellm_mod is None:
        if not LITELLM_AVAILABLE:
            raise RuntimeError("litellm is not installed. Run: pip install litellm")
        import litellm as _lm
        _litellm_mod = _lm
    return _litellm_mod

POPULAR_CLOUD_MODELS: list[str] = [
    "openai/gpt-4o",
    "openai/gpt-4.1",
    "anthropic/claude-sonnet-4-5",
    "gemini/gemini-2.5-flash",
    "gemini/gemini-2.5-pro",
    "deepseek/deepseek-chat",
    "openrouter/auto",
    "groq/llama-3.3-70b-versatile",
]


def check_ollama_health() -> tuple[bool, list[str]]:
    """Return (is_alive, list_of_installed_model_tags)."""
    if not OLLAMA_AVAILABLE or _ollama_mod is None:
        return False, []
    try:
        data = _ollama_mod.list()
        models = getattr(data, "models", None)
        if models is None and isinstance(data, dict):
            models = data.get("models", [])
        tags: list[str] = []
        for m in models or []:
            name = getattr(m, "model", None) or (m.get("model") if isinstance(m, dict) else None)
            if not name:
                name = getattr(m, "name", None) or (m.get("name") if isinstance(m, dict) else None)
            if name:
                tags.append(str(name))
        return True, sorted(tags)
    except Exception:
        return False, []


def _normalize_messages_for_cloud(messages: list[Any]) -> list[dict[str, str]]:
    norm: list[dict[str, str]] = []
    for m in messages:
        if isinstance(m, dict):
            role = str(m.get("role") or "user")
            if role == "tool":
                role = "user"
            content = str(m.get("content") or "")
        else:
            role = str(getattr(m, "role", "assistant") or "assistant")
            content = str(getattr(m, "content", "") or "")
        if content:
            norm.append({"role": role, "content": content})
    return norm


def call_llm(
    model_name: str,
    messages: list[Any],
    cfg: AgentConfig,
    tools: list[Callable[..., Any]] | None = None,
    on_chunk: Callable[[str], None] | None = None,
) -> Any:
    """Invoke Ollama (local) or LiteLLM (cloud) with optional token streaming."""
    if is_cloud_model(model_name):
        lm = _get_litellm()
        norm = _normalize_messages_for_cloud(messages)
        if on_chunk is not None and cfg.stream:
            stream_res = lm.completion(
                model=model_name,
                messages=norm,
                temperature=cfg.temperature,
                max_tokens=cfg.num_predict,
                stream=True,
            )
            full_text = ""
            for chunk in stream_res:
                delta = ""
                try:
                    choices = getattr(chunk, "choices", None) or []
                    if choices:
                        d = getattr(choices[0], "delta", None)
                        delta = getattr(d, "content", None) or ""
                except Exception:
                    delta = ""
                if delta:
                    full_text += delta
                    on_chunk(delta)
            return SimpleNamespace(
                message=SimpleNamespace(role="assistant", content=full_text, tool_calls=[])
            )

        res = lm.completion(
            model=model_name,
            messages=norm,
            temperature=cfg.temperature,
            max_tokens=cfg.num_predict,
        )
        txt = res.choices[0].message.content or ""
        return SimpleNamespace(message=SimpleNamespace(role="assistant", content=txt, tool_calls=[]))

    # Local Ollama
    if not OLLAMA_AVAILABLE or _ollama_chat is None:
        raise RuntimeError("ollama package is not installed. Run: pip install ollama")

    kwargs: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "tools": tools,
        "keep_alive": cfg.ollama_keep_alive,
        "options": {
            "temperature": cfg.temperature,
            "repeat_penalty": 1.05,
            "num_ctx": cfg.num_ctx,
            "num_predict": cfg.num_predict,
        },
        "think": False,
    }
    if "timeout" in _ollama_chat.__code__.co_varnames:
        kwargs["timeout"] = cfg.ollama_timeout

    # When tools are enabled, Ollama handles tool_calls cleanly in non-stream mode;
    # stream directly when no tools are attached.
    if on_chunk is not None and cfg.stream and not tools:
        kwargs["stream"] = True
        full_text = ""
        for part in _ollama_chat(**kwargs):
            msg = getattr(part, "message", None) or (part.get("message") if isinstance(part, dict) else None)
            piece = getattr(msg, "content", None) if msg is not None else None
            if piece is None and isinstance(msg, dict):
                piece = msg.get("content")
            if piece:
                full_text += str(piece)
                on_chunk(str(piece))
        return SimpleNamespace(message=SimpleNamespace(role="assistant", content=full_text, tool_calls=[]))

    return _ollama_chat(**kwargs)
