import json

from app.channels.messages.channel import MessagesChannel, send_text
from app.core.events import REPLIES_FILE, list_events, read_json_lines
from app.core.graph import GraphError
from app.core.llm import generate_reply

HISTORY_LIMIT = 30
channel = MessagesChannel()


def conversation_history(page_id: str, user_id: str, text: str) -> list[dict]:
    received = {}
    for row in list_events():
        if row["page_id"] == page_id and row["sender_id"] == user_id and row["text"]:
            mid = json.loads(row["raw"])["message"].get("mid")
            received[mid] = (row["time"] or 0, "user", row["text"])
    sent = [
        (reply["time"], "assistant", reply["text"])
        for reply in read_json_lines(REPLIES_FILE)
        if reply["page_id"] == page_id and reply["user_id"] == user_id
    ]
    history = [
        {"role": role, "content": content}
        for _, role, content in sorted([*received.values(), *sent], key=lambda row: row[0])
    ]
    current = {"role": "user", "content": text}
    for index in reversed(range(len(history))):
        if history[index] == current:
            del history[index]
            break
    return [*history, current][-HISTORY_LIMIT:]


def reply_to_message(page_id: str, user_id: str, text: str) -> None:
    reply = generate_reply(conversation_history(page_id, user_id, text), channel.prompt)
    if reply:
        try:
            send_text(page_id, user_id, reply)
        except GraphError as error:
            print(f"Automatic reply failed: {error}", flush=True)
