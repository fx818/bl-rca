from __future__ import annotations

import json
import functools
import threading
from datetime import datetime, timezone
from pathlib import Path
from string import Template

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
OVERRIDES_FILE = PROMPTS_DIR / "overrides.json"

AGENT_NAMES = ["approval_agent", "dau_agent", "traffic_agent", "holiday_agent", "synthesizer"]
DISPLAY_NAMES = {
    "approval_agent": "Approval Agent",
    "dau_agent": "DAU Agent",
    "traffic_agent": "Traffic Agent",
    "holiday_agent": "Holiday Agent",
    "synthesizer": "Synthesizer",
}

_lock = threading.Lock()
# Schema: {name: {"current": str, "history": [{"content": str, "saved_at": str}]}}
_overrides: dict[str, dict] = {}
_HISTORY_MAX = 5


def _migrate_entry(val) -> dict:
    """Migrate flat string override to versioned dict."""
    if isinstance(val, str):
        return {"current": val, "history": []}
    return val


def _load_overrides() -> None:
    global _overrides
    if OVERRIDES_FILE.exists():
        try:
            raw = json.loads(OVERRIDES_FILE.read_text(encoding="utf-8"))
            _overrides = {k: _migrate_entry(v) for k, v in raw.items()}
        except Exception:
            _overrides = {}
    else:
        _overrides = {}


_load_overrides()


def _persist() -> None:
    OVERRIDES_FILE.parent.mkdir(parents=True, exist_ok=True)
    OVERRIDES_FILE.write_text(json.dumps(_overrides, indent=2, ensure_ascii=False), encoding="utf-8")


@functools.lru_cache(maxsize=None)
def _load_default(name: str) -> str:
    path = PROMPTS_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")


def get_default_content(name: str) -> str:
    return _load_default(name)


def get_active_content(name: str) -> str:
    with _lock:
        entry = _overrides.get(name)
        if entry and isinstance(entry, dict) and entry.get("current"):
            return entry["current"]
    return _load_default(name)


def is_overridden(name: str) -> bool:
    with _lock:
        entry = _overrides.get(name)
        return bool(entry and isinstance(entry, dict) and entry.get("current"))


def save_override(name: str, content: str) -> None:
    with _lock:
        existing = _overrides.get(name, {})
        if isinstance(existing, str):
            existing = _migrate_entry(existing)
        old_content = existing.get("current")
        history = list(existing.get("history", []))
        if old_content:
            history = [{"content": old_content, "saved_at": datetime.now(timezone.utc).isoformat()}] + history
            history = history[:_HISTORY_MAX]
        _overrides[name] = {"current": content, "history": history}
        _persist()


def restore_default(name: str) -> None:
    with _lock:
        existing = _overrides.get(name, {})
        if isinstance(existing, dict) and existing.get("current"):
            history = list(existing.get("history", []))
            history = [{"content": existing["current"], "saved_at": datetime.now(timezone.utc).isoformat()}] + history
            _overrides[name] = {"current": None, "history": history[:_HISTORY_MAX]}
        else:
            _overrides.pop(name, None)
        _persist()


def get_history(name: str) -> list[dict]:
    with _lock:
        entry = _overrides.get(name)
        if isinstance(entry, dict):
            return [
                {"content": h["content"], "saved_at": h["saved_at"]}
                for h in entry.get("history", [])
            ]
    return []


def render(name: str, **kwargs) -> str:
    return Template(get_active_content(name)).safe_substitute(**kwargs)


def reload_all() -> None:
    _load_default.cache_clear()
    _load_overrides()


def all_prompts() -> list[dict]:
    return [
        {
            "name": name,
            "display": DISPLAY_NAMES.get(name, name),
            "content": get_active_content(name),
            "default_content": get_default_content(name),
            "is_overridden": is_overridden(name),
        }
        for name in AGENT_NAMES
    ]
