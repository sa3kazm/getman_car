"""Стан агента, який переживає перезапуск програми."""
import json

from src.utils import resolve_path


def empty_state() -> dict:
    return {
        "commented_post_ids": [],
        "sent_texts": [],
        "processed_message_ids": [],
        "skipped_message_ids": [],
        "reply_attempts": {},
        "declined_post_ids": [],
        "dialogs": {},
    }


def load_state(relative: str) -> dict:
    path = resolve_path(relative)
    state = empty_state()
    if not path.exists():
        return state
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return state
    if not isinstance(raw, dict):
        return state
    for key, value in state.items():
        if key in raw and isinstance(raw[key], type(value)):
            state[key] = raw[key]
    return state


def save_state(relative: str, state: dict) -> None:
    path = resolve_path(relative)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def stopped(relative: str) -> bool:
    return resolve_path(relative).exists()
