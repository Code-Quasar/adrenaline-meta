import re
from collections.abc import Callable
from datetime import datetime
from functools import partial

from app.channels.base import Entry, Page, Thread
from app.channels.messages.prompt import build_prompt
from app.core import graph
from app.core.events import save_reply
from app.core.graph import GraphError
from app.core.tokens import get_page_token, list_pages

CONVERSATION_ID = re.compile(r"[\w=-]+", re.ASCII)
MESSAGE_LIMIT = 30
MAX_TEXT_LENGTH = 2000


def milliseconds(iso_time: str) -> int:
    return int(datetime.fromisoformat(iso_time).timestamp() * 1000)


def customer_of(conversation: dict, page_id: str) -> dict:
    participants = conversation.get("participants", {}).get("data", [])
    return next((person for person in participants if person["id"] != page_id), {})


def send_text(page_id: str, recipient_id: str, text: str) -> None:
    token = get_page_token(page_id)
    if not token:
        raise GraphError("No token for this Page.")
    graph.post(
        f"{page_id}/messages",
        token,
        json={
            "recipient": {"id": recipient_id},
            "messaging_type": "RESPONSE",
            "message": {"text": text[:MAX_TEXT_LENGTH]},
        },
    )
    save_reply(page_id, recipient_id, text[:MAX_TEXT_LENGTH])


class MessagesChannel:
    name = "messages"
    label = "Messages"
    closed_label = "reply window closed"
    max_text_length = MAX_TEXT_LENGTH
    prompt = build_prompt()
    tools = ()

    def list_pages(self) -> list[Page]:
        return [Page(page["page_id"], page["name"]) for page in list_pages()]

    def list_threads(self, page_id: str) -> list[Thread]:
        token = get_page_token(page_id)
        if not token:
            raise GraphError("No token for this Page.")
        params = {
            "platform": "messenger",
            "fields": "participants,updated_time,snippet,message_count,can_reply",
            "limit": 100,
        }
        page_name = next(
            (page["name"] for page in list_pages() if page["page_id"] == page_id),
            page_id,
        )
        threads = []
        for item in graph.get_all(f"{page_id}/conversations", token, params):
            customer = customer_of(item, page_id)
            threads.append(
                Thread(
                    id=item["id"],
                    page=Page(page_id, page_name),
                    title=customer.get("name", "unknown"),
                    can_reply=item.get("can_reply", False),
                    reply_to=customer.get("id", ""),
                    updated_time=milliseconds(item["updated_time"]),
                    preview=item.get("snippet", ""),
                    count=item.get("message_count", 0),
                )
            )
        return threads

    def get_thread(self, page_id: str, thread_id: str) -> Thread | None:
        token = get_page_token(page_id)
        if not token or not CONVERSATION_ID.fullmatch(thread_id):
            return None
        fields = (
            "participants,can_reply,"
            f"messages.limit({MESSAGE_LIMIT}){{message,from,created_time}}"
        )
        body = graph.get(thread_id, token, {"fields": fields})
        participants = body.get("participants", {}).get("data", [])
        if not any(person["id"] == page_id for person in participants):
            return None
        customer = customer_of(body, page_id)
        messages = [
            Entry(
                from_page=message.get("from", {}).get("id") == page_id,
                text=message.get("message", ""),
                time=milliseconds(message["created_time"]),
                author=message.get("from", {}).get("name", "unknown"),
            )
            for message in reversed(body.get("messages", {}).get("data", []))
        ]
        page_name = next(
            (page["name"] for page in list_pages() if page["page_id"] == page_id),
            page_id,
        )
        return Thread(
            id=thread_id,
            page=Page(page_id, page_name),
            title=customer.get("name", "unknown"),
            can_reply=body.get("can_reply", False),
            reply_to=customer.get("id", ""),
            entries=messages,
            count=len(messages),
        )

    def send(self, thread: Thread, text: str) -> None:
        send_text(thread.page.id, thread.reply_to, text)

    def event_jobs(self, event: dict) -> list[Callable[[], None]]:
        from app.channels.messages.auto_reply import reply_to_message

        return [
            partial(reply_to_message, page_id, user_id, text)
            for page_id, user_id, text in new_text_messages(event)
        ]


def new_text_messages(event: dict) -> list[tuple[str, str, str]]:
    messages = []
    for entry in event.get("entry", []):
        for item in entry.get("messaging", []):
            message = item.get("message", {})
            text = message.get("text")
            message_id = message.get("mid")
            if not text or message.get("is_echo") or message_id in seen_message_ids:
                continue
            seen_message_ids.add(message_id)
            messages.append((entry["id"], item["sender"]["id"], text))
    return messages


seen_message_ids: set[str] = set()
