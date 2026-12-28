from app.core import graph
from app.core.graph import GraphError
from app.core.tokens import get_page_token

MAX_TEXT_LENGTH = 2000  # Messenger rejects longer messages


def send_message(page_id: str, recipient_id: str, text: str) -> bool:
    """Send a text reply from a connected Page to a customer."""
    return send_error(page_id, recipient_id, text) is None


def send_error(page_id: str, recipient_id: str, text: str) -> str | None:
    """Send like `send_message`, but return why it failed, or None if it was sent."""
    token = get_page_token(page_id)
    if not token:
        print(f"No token for Page {page_id}: reply not sent", flush=True)
        return "No token for this Page."
    try:
        graph.post(
            f"{page_id}/messages",
            token,
            json={
                "recipient": {"id": recipient_id},
                "messaging_type": "RESPONSE",
                "message": {"text": text[:MAX_TEXT_LENGTH]},
            },
        )
    except GraphError as error:
        print(f"Sending from Page {page_id} failed: {error}", flush=True)
        return str(error)
    return None
