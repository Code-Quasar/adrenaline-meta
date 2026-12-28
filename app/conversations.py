import json
from pathlib import Path

from app import events


def _read_json_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def get_conversations() -> list[dict]:
    """Return one conversation per (Page, user), the most recently active first."""
    conversations: dict[tuple[str, str], list[dict]] = {}
    seen_message_ids = set()

    for event in _read_json_lines(events.EVENTS_FILE):
        for entry in event.get("entry", []):
            for item in entry.get("messaging", []):
                message = item.get("message", {})
                text = message.get("text")
                # Skip the Page's own messages and repeated deliveries.
                if (
                    not text
                    or message.get("is_echo")
                    or message.get("mid") in seen_message_ids
                ):
                    continue
                seen_message_ids.add(message.get("mid"))
                key = (entry["id"], item["sender"]["id"])
                conversations.setdefault(key, []).append(
                    {"from": "user", "text": text, "time": item["timestamp"]}
                )

    for reply in _read_json_lines(events.REPLIES_FILE):
        key = (reply["page_id"], reply["user_id"])
        conversations.setdefault(key, []).append(
            {"from": "agent", "text": reply["text"], "time": reply["time"]}
        )

    result = [
        {
            "page_id": page_id,
            "user_id": user_id,
            "messages": sorted(messages, key=lambda message: message["time"]),
        }
        for (page_id, user_id), messages in conversations.items()
    ]
    result.sort(key=lambda c: c["messages"][-1]["time"], reverse=True)
    return result
