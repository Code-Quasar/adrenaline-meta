import json
import os
from pathlib import Path

EVENTS_FILE = Path(__file__).parent.parent / "data" / "events.txt"


def save_event(event: dict) -> None:
    """Append the event as one JSON line."""
    EVENTS_FILE.parent.mkdir(exist_ok=True)
    # Owner-only permissions: the file holds customer messages.
    fd = os.open(EVENTS_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as file:
        file.write(json.dumps(event) + "\n")


def read_events() -> str:
    if not EVENTS_FILE.exists():
        return ""
    return EVENTS_FILE.read_text(encoding="utf-8")
