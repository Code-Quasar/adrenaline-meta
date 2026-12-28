import json
import os
import time
from pathlib import Path

EVENTS_FILE = Path(__file__).parent.parent.parent / "data" / "events.txt"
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


def read_json_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def list_events() -> list[dict]:
    """Return one row per messaging item, the latest received first."""
    rows = []
    for event in read_json_lines(EVENTS_FILE):
        for entry in event.get("entry") or [event]:
            for item in entry.get("messaging") or [{}]:
                time_ms = item.get("timestamp") or entry.get("time")
                rows.append(
                    {
                        "page_id": entry.get("id"),
                        "sender_id": item.get("sender", {}).get("id"),
                        "text": item.get("message", {}).get("text"),
                        "time": time_ms if isinstance(time_ms, int) else None,
                        "raw": json.dumps(item or entry, indent=2, ensure_ascii=False),
                    }
                )
    return rows[::-1]


def read_events() -> str:
    if not EVENTS_FILE.exists():
        return ""
    return EVENTS_FILE.read_text(encoding="utf-8")
