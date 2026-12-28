import json
import os
import time
from pathlib import Path

EVENTS_FILE = Path(__file__).parent.parent / "data" / "events.txt"
REPLIES_FILE = EVENTS_FILE.with_name("replies.txt")


def _append_json_line(path: Path, record: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    # Owner-only permissions: the file holds customer messages.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")


def save_event(event: dict) -> None:
    """Append the event as one JSON line."""
    _append_json_line(EVENTS_FILE, event)


def save_reply(page_id: str, user_id: str, text: str) -> None:
    """Append a sent reply as one JSON line; `time` is in ms, like Meta's."""
    _append_json_line(
        REPLIES_FILE,
        {
            "page_id": page_id,
            "user_id": user_id,
            "text": text,
            "time": int(time.time() * 1000),
        },
    )


def read_events() -> str:
    if not EVENTS_FILE.exists():
        return ""
    return EVENTS_FILE.read_text(encoding="utf-8")
