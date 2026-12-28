import re
from datetime import datetime

import httpx

from app.config import settings
from app.tokens import get_page_token, list_pages

CONVERSATION_ID = re.compile(r"[\w=-]+", re.ASCII)
MESSAGE_LIMIT = 30


class GraphError(Exception):
    """A Graph request failed. The message is safe to show: it has no token."""


def graph_get(url: str, token: str, params: dict | None = None) -> dict:
    try:
        response = httpx.get(
            url, params=params, headers={"Authorization": f"Bearer {token}"}
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as error:
        print(f"Meta request failed: {error.response.text}", flush=True)
        try:
            detail = error.response.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            detail = f"HTTP {error.response.status_code}"
        raise GraphError(detail) from None
    except (httpx.HTTPError, ValueError) as error:
        # The exception message may contain a URL with the token.
        raise GraphError(type(error).__name__) from None


def graph_url(path: str) -> str:
    return f"https://graph.facebook.com/{settings.meta_graph_api_version}/{path}"


def milliseconds(iso_time: str) -> int:
    return int(datetime.fromisoformat(iso_time).timestamp() * 1000)


def customer_of(conversation: dict, page_id: str) -> dict:
    participants = conversation.get("participants", {}).get("data", [])
    return next((p for p in participants if p["id"] != page_id), {})


def list_page_conversations(page_id: str, token: str) -> list[dict]:
    conversations = []
    url = graph_url(f"{page_id}/conversations")
    params = {
        "platform": "messenger",
        "fields": "participants,updated_time,snippet,message_count,can_reply",
        "limit": 100,
    }
    while url:
        body = graph_get(url, token, params)
        for item in body["data"]:
            customer = customer_of(item, page_id)
            conversations.append(
                {
                    "page_id": page_id,
                    "conversation_id": item["id"],
                    "user_id": customer.get("id"),
                    "user_name": customer.get("name", "unknown"),
                    "updated_time": milliseconds(item["updated_time"]),
                    "snippet": item.get("snippet", ""),
                    "message_count": item.get("message_count"),
                    "can_reply": item.get("can_reply", False),
                }
            )
        # The "next" URL already carries the query parameters.
        url, params = body.get("paging", {}).get("next"), None
    return conversations


def get_conversation(page_id: str, conversation_id: str) -> dict | None:
    """Return a Page's conversation with its last messages, oldest first."""
    token = get_page_token(page_id)
    # The ID goes into the Graph URL, so reject anything that could change it.
    if not token or not CONVERSATION_ID.fullmatch(conversation_id):
        return None
    fields = (
        "participants,can_reply,"
        f"messages.limit({MESSAGE_LIMIT}){{message,from,created_time}}"
    )
    body = graph_get(graph_url(conversation_id), token, {"fields": fields})
    participants = body.get("participants", {}).get("data", [])
    if not any(p["id"] == page_id for p in participants):
        return None
    customer = customer_of(body, page_id)
    # Graph returns the newest message first.
    messages = [
        {
            "from_page": message["from"]["id"] == page_id,
            "text": message.get("message", ""),
            "time": milliseconds(message["created_time"]),
        }
        for message in reversed(body.get("messages", {}).get("data", []))
    ]
    return {
        "page_id": page_id,
        "conversation_id": conversation_id,
        "user_id": customer.get("id"),
        "user_name": customer.get("name", "unknown"),
        "can_reply": body.get("can_reply", False),
        "messages": messages,
    }


def get_conversations() -> tuple[list[dict], list[dict]]:
    """Return the conversations of all connected Pages, newest first, and errors."""
    conversations, errors = [], []
    for page in list_pages():
        page_id = page["page_id"]
        try:
            conversations += list_page_conversations(
                page_id, get_page_token(page_id)
            )
        except GraphError as error:
            errors.append({"page_id": page_id, "error": str(error)})
    conversations.sort(key=lambda c: c["updated_time"], reverse=True)
    return conversations, errors
