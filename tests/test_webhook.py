import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.channels.messages import auto_reply
from app.main import app


def signed_post(client, payload):
    body = json.dumps(payload).encode()
    signature = hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    return client.post("/webhook", content=body, headers={"X-Hub-Signature-256": f"sha256={signature}"})


def test_redelivered_message_is_replied_once(monkeypatch):
    sends = []
    monkeypatch.setattr(
        auto_reply, "generate_reply", lambda *args, **kwargs: "ahla"
    )
    monkeypatch.setattr(
        auto_reply,
        "send_text",
        lambda page_id, user_id, text: sends.append((page_id, user_id, text)),
    )
    message = {"sender": {"id": "USER"}, "timestamp": 1, "message": {"mid": "m1", "text": "salem"}}
    payload = {"object": "page", "entry": [{"id": "PAGE", "messaging": [message]}]}

    client = TestClient(app)
    first = signed_post(client, payload)
    second = signed_post(client, payload)

    assert first.text == second.text == "EVENT_RECEIVED"
    assert sends == [("PAGE", "USER", "ahla")]
