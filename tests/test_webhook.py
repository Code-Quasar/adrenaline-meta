import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app import replies
from app.main import app


def signed_post(client, payload):
    body = json.dumps(payload).encode()
    signature = hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    return client.post("/webhook", content=body, headers={"X-Hub-Signature-256": f"sha256={signature}"})


def test_redelivered_message_is_replied_once(monkeypatch):
    sends = []
    monkeypatch.setattr(replies, "generate_reply", lambda *args, **kwargs: "ahla")
    monkeypatch.setattr(replies, "send_message", lambda *args: sends.append(args) or True)
    message = {"sender": {"id": "USER"}, "timestamp": 1, "message": {"mid": "m1", "text": "salem"}}
    payload = {"object": "page", "entry": [{"id": "PAGE", "messaging": [message]}]}

    client = TestClient(app)
    first = signed_post(client, payload)
    second = signed_post(client, payload)

    assert first.text == second.text == "EVENT_RECEIVED"
    assert sends == [("PAGE", "USER", "ahla")]
