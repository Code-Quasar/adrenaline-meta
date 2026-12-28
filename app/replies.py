from app.events import save_reply
from app.llm import generate_reply
from app.messenger import MAX_TEXT_LENGTH, send_message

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


def reply_to_message(page_id: str, sender_id: str, text: str) -> None:
    reply = generate_reply([{"role": "user", "content": text}])
    if reply and send_message(page_id, sender_id, reply):
        save_reply(page_id, sender_id, reply[:MAX_TEXT_LENGTH])
