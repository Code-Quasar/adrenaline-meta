import httpx

from app.config import settings
from app.tokens import get_page_token

MAX_TEXT_LENGTH = 2000  # Messenger rejects longer messages


def send_message(page_id: str, recipient_id: str, text: str) -> bool:
    """Send a text reply from a connected Page to a customer."""
    token = get_page_token(page_id)
    if not token:
        print(f"No token for Page {page_id}: reply not sent", flush=True)
        return False
    try:
        response = httpx.post(
            f"https://graph.facebook.com/{settings.meta_graph_api_version}/{page_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "recipient": {"id": recipient_id},
                "messaging_type": "RESPONSE",
                "message": {"text": text[:MAX_TEXT_LENGTH]},
            },
        )
    except httpx.HTTPError as error:
        print(f"Sending from Page {page_id} failed: {type(error).__name__}", flush=True)
        return False
    if response.is_error:
        print(f"Sending from Page {page_id} failed: {response.text}", flush=True)
    return response.is_success
