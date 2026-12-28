import json

from app.core.events import REPLIES_FILE, list_events, read_json_lines, save_reply
from app.core.llm import generate_reply
from app.messenger import MAX_TEXT_LENGTH, send_message

HISTORY_LIMIT = 30

# Meta can deliver a message more than once; forgotten on restart.
seen_message_ids: set[str] = set()


def new_text_messages(event: dict) -> list[tuple[str, str, str]]:
    """Return (page_id, sender_id, text) for each customer text not seen before."""
    messages = []
    for entry in event.get("entry", []):
        for item in entry.get("messaging", []):
            message = item.get("message", {})
            text = message.get("text")
            message_id = message.get("mid")
            # An echo is a message sent by the Page itself.
            if not text or message.get("is_echo") or message_id in seen_message_ids:
                continue
            seen_message_ids.add(message_id)
            messages.append((entry["id"], item["sender"]["id"], text))
    return messages


def conversation_history(page_id: str, user_id: str, text: str) -> list[dict]:
    """Return the latest saved messages with a customer, ending with `text`."""
    received = {}
    for row in list_events():
        if row["page_id"] == page_id and row["sender_id"] == user_id and row["text"]:
            # Keyed by message ID because Meta can deliver a message twice.
            mid = json.loads(row["raw"])["message"].get("mid")
            received[mid] = (row["time"] or 0, "user", row["text"])
    sent = [
        (reply["time"], "assistant", reply["text"])
        for reply in read_json_lines(REPLIES_FILE)
        if reply["page_id"] == page_id and reply["user_id"] == user_id
    ]
    history = [
        {"role": role, "content": content}
        for _, role, content in sorted([*received.values(), *sent], key=lambda m: m[0])
    ]
    # An earlier reply may have been saved after `text` arrived; keep `text` last.
    current = {"role": "user", "content": text}
    for index in reversed(range(len(history))):
        if history[index] == current:
            del history[index]
            break
    return [*history, current][-HISTORY_LIMIT:]


def reply_to_message(page_id: str, sender_id: str, text: str) -> None:
    reply = generate_reply(conversation_history(page_id, sender_id, text))
    if reply and send_message(page_id, sender_id, reply):
        save_reply(page_id, sender_id, reply[:MAX_TEXT_LENGTH])
