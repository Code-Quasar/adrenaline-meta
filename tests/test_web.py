from fastapi.testclient import TestClient

from app.channels import CHANNELS
from app.channels.base import Entry, Page, Thread
from app.core.graph import GraphError
from app.main import app

messages = CHANNELS[0]


def thread(entries=None):
    return Thread(
        "t_1",
        Page("PAGE", "Shop"),
        "Sami",
        True,
        "USER",
        entries=entries or [],
    )


def test_one_failing_page_keeps_the_others(monkeypatch):
    def list_threads(page_id):
        if page_id == "BROKEN":
            raise GraphError("Missing permission", code=200)
        return [thread([Entry(False, "salem", 1)])]

    monkeypatch.setattr(messages, "list_pages", lambda: [
        Page("BROKEN", "Broken"),
        Page("PAGE", "Shop"),
    ])
    monkeypatch.setattr(messages, "list_threads", list_threads)

    response = TestClient(app).get("/messages/view")

    assert "Sami" in response.text and "Log in again" in response.text


def test_preview_without_text_does_not_call_the_llm(monkeypatch):
    calls = []
    monkeypatch.setattr(messages, "get_thread", lambda *args: thread())
    monkeypatch.setattr("app.web.routes.generate_reply", lambda *args: calls.append(args))

    response = TestClient(app).post("/messages/view/PAGE/t_1/preview")

    assert "There is no text to reply to." in response.text
    assert calls == []


def test_send_redirects(monkeypatch):
    monkeypatch.setattr(messages, "get_thread", lambda *args: thread())
    sent = []
    monkeypatch.setattr(messages, "send", lambda current, text: sent.append(text))

    response = TestClient(app).post(
        "/messages/view/PAGE/t_1/send",
        data={"text": "ahla"},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert sent == ["ahla"]


def test_failed_llm_preview_is_502(monkeypatch):
    sent = []
    monkeypatch.setattr(messages, "get_thread", lambda *args: thread([Entry(False, "salem", 1)]))
    monkeypatch.setattr("app.web.routes.generate_reply", lambda *args: None)
    monkeypatch.setattr(messages, "send", lambda *args: sent.append(args))

    response = TestClient(app).post("/messages/view/PAGE/t_1/preview")

    assert response.status_code == 502
    assert sent == []


def test_old_conversations_route_is_gone():
    assert TestClient(app).get("/conversations/view").status_code == 404
