"""Persistent lessons memory, conversation session storage, and token accounting."""

from __future__ import annotations

import datetime
import json
import os
import re
from typing import Any

from .config import GLOBAL_STATE_DIR, SESSIONS_DIR

MEMORY_DIR_NAME = ".memory"


def now_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimate (~4 chars per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def estimate_messages_tokens(messages: list[Any]) -> int:
    total = 0
    for m in messages:
        if isinstance(m, dict):
            total += estimate_tokens(str(m.get("content") or "")) + 4
        else:
            total += estimate_tokens(str(getattr(m, "content", "") or "")) + 4
    return total


def _memory_file(workspace: str) -> str:
    mem_dir = os.path.join(workspace, MEMORY_DIR_NAME)
    os.makedirs(mem_dir, exist_ok=True)
    return os.path.join(mem_dir, "memory.json")


def load_memory(workspace: str, max_lessons: int = 100) -> dict[str, list[Any]]:
    path = _memory_file(workspace)
    default_mem: dict[str, list[Any]] = {"lessons": [], "notes": []}
    if not os.path.isfile(path):
        return default_mem
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return default_mem
        return {
            "lessons": (data.get("lessons") if isinstance(data.get("lessons"), list) else [])[-max_lessons:],
            "notes": (data.get("notes") if isinstance(data.get("notes"), list) else [])[-50:],
        }
    except Exception:
        return default_mem


def save_memory(workspace: str, mem: dict[str, list[Any]], max_lessons: int = 100) -> None:
    path = _memory_file(workspace)
    payload = {
        "lessons": (mem.get("lessons") or [])[-max_lessons:],
        "notes": (mem.get("notes") or [])[-50:],
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def record_lesson(workspace: str, kind: str, summary: str, max_lessons: int = 100) -> None:
    cleaned = " ".join((summary or "").strip().split())
    if not cleaned:
        return
    mem = load_memory(workspace, max_lessons=max_lessons)
    key = re.sub(r"\d+", "#", cleaned.lower())[:140]
    for item in mem["lessons"]:
        if isinstance(item, dict) and item.get("key") == key:
            item["count"] = int(item.get("count") or 1) + 1
            item["updated_at"] = now_iso()
            save_memory(workspace, mem, max_lessons=max_lessons)
            return
    mem["lessons"].append({
        "key": key,
        "kind": kind,
        "summary": cleaned[:280],
        "count": 1,
        "updated_at": now_iso(),
    })
    save_memory(workspace, mem, max_lessons=max_lessons)


def consolidate_memory(workspace: str, max_lessons: int = 100) -> tuple[int, int]:
    mem = load_memory(workspace, max_lessons=max_lessons)
    raw = [x for x in (mem.get("lessons") or []) if isinstance(x, dict)]
    before_cnt = len(raw)
    merged: dict[str, dict[str, Any]] = {}
    for item in raw:
        summary = " ".join(str(item.get("summary") or "").strip().split())
        if not summary:
            continue
        key = str(item.get("key") or re.sub(r"\d+", "#", summary.lower())[:140])
        if key not in merged:
            merged[key] = {
                "key": key,
                "kind": str(item.get("kind") or "lesson"),
                "summary": summary[:280],
                "count": int(item.get("count") or 1),
                "updated_at": str(item.get("updated_at") or now_iso()),
            }
        else:
            merged[key]["count"] += int(item.get("count") or 1)
            if str(item.get("updated_at") or "") >= merged[key]["updated_at"]:
                merged[key]["updated_at"] = str(item.get("updated_at") or now_iso())
                merged[key]["summary"] = summary[:280]
    mem["lessons"] = sorted(
        merged.values(),
        key=lambda x: (int(x.get("count") or 1), str(x.get("updated_at") or "")),
    )[-max_lessons:]
    save_memory(workspace, mem, max_lessons=max_lessons)
    return before_cnt, len(mem["lessons"])


def relevant_lessons_block(workspace: str, user_prompt: str, max_items: int = 5) -> str:
    mem = load_memory(workspace)
    lessons = mem.get("lessons") or []
    if not lessons:
        return ""
    tokens = {t for t in re.findall(r"[a-zA-Z0-9_]{3,}", (user_prompt or "").lower())}
    scored: list[tuple[int, str]] = []
    for item in lessons:
        if not isinstance(item, dict):
            continue
        txt = str(item.get("summary") or "").strip()
        if not txt:
            continue
        overlap = sum(1 for tok in tokens if tok in txt.lower())
        scored.append((overlap * 10 + min(int(item.get("count") or 1), 5), txt))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    top = [txt for _, txt in scored[:max_items]]
    return "PERSISTENT LESSONS:\n" + "\n".join(f"- {t}" for t in top) if top else ""


# ── Session persistence ────────────────────────────────────────────────────────

def _safe_session_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "-", (name or "").strip()).strip("-.")
    return cleaned[:60] or datetime.datetime.now().strftime("session-%Y%m%d-%H%M%S")


def _serialize_message(msg: Any) -> dict[str, Any]:
    if isinstance(msg, dict):
        return {
            "role": str(msg.get("role") or "user"),
            "content": str(msg.get("content") or ""),
            **({"tool_name": msg["tool_name"]} if "tool_name" in msg else {}),
        }
    return {
        "role": str(getattr(msg, "role", "assistant")),
        "content": str(getattr(msg, "content", "") or ""),
    }


def save_session(
    name: str,
    messages: list[Any],
    model: str,
    workspace: str,
    editable_files: set[str],
    readonly_files: set[str],
) -> str:
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    sname = _safe_session_name(name)
    path = os.path.join(SESSIONS_DIR, f"{sname}.json")
    payload = {
        "name": sname,
        "saved_at": now_iso(),
        "model": model,
        "workspace": workspace,
        "editable_files": sorted(editable_files),
        "readonly_files": sorted(readonly_files),
        "messages": [_serialize_message(m) for m in messages],
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return sname


def load_session(name: str) -> dict[str, Any]:
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    sname = _safe_session_name(name)
    path = os.path.join(SESSIONS_DIR, f"{sname}.json")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Session '{sname}' not found.")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def list_sessions() -> list[dict[str, Any]]:
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    items: list[dict[str, Any]] = []
    for fn in sorted(os.listdir(SESSIONS_DIR)):
        if not fn.endswith(".json"):
            continue
        full = os.path.join(SESSIONS_DIR, fn)
        try:
            with open(full, "r", encoding="utf-8") as f:
                data = json.load(f)
            items.append({
                "name": data.get("name", fn[:-5]),
                "saved_at": data.get("saved_at", ""),
                "model": data.get("model", ""),
                "messages": len(data.get("messages") or []),
                "workspace": data.get("workspace", ""),
            })
        except Exception:
            continue
    return sorted(items, key=lambda x: x.get("saved_at", ""), reverse=True)


def delete_session(name: str) -> bool:
    sname = _safe_session_name(name)
    path = os.path.join(SESSIONS_DIR, f"{sname}.json")
    if os.path.isfile(path):
        os.remove(path)
        return True
    return False


def ensure_global_state() -> None:
    os.makedirs(GLOBAL_STATE_DIR, exist_ok=True)
    os.makedirs(SESSIONS_DIR, exist_ok=True)
