from app.channels.base import Page, Thread
from app.channels.messages import channel as messages_module
from app.channels.messages.channel import MessagesChannel

channel = MessagesChannel()


def test_conversation_becomes_a_thread(monkeypatch):
    monkeypatch.setattr(messages_module, "get_page_token", lambda page_id: "token")
    monkeypatch.setattr(
        messages_module.graph,
        "get",
        lambda *args, **kwargs: {
            "participants": {"data": [{"id": "PAGE"}, {"id": "USER", "name": "Sami"}]},
            "can_reply": True,
            "messages": {
                "data": [
                    {"from": {"id": "PAGE"}, "message": "ahla", "created_time": "2026-01-02T00:00:00+0000"},
                    {"from": {"id": "USER"}, "message": "salem", "created_time": "2026-01-01T00:00:00+0000"},
                ]
            },
        },
    )

    thread = channel.get_thread("PAGE", "t_1")

    assert (thread.title, thread.reply_to) == ("Sami", "USER")
    assert [entry.text for entry in thread.entries] == ["salem", "ahla"]


def test_send_posts_to_the_page(monkeypatch):
    posted = []
    monkeypatch.setattr(messages_module, "get_page_token", lambda page_id: "token")
    monkeypatch.setattr(
        messages_module.graph,
        "post",
        lambda path, token, **kwargs: posted.append(path),
    )
    monkeypatch.setattr(messages_module, "save_reply", lambda *args: None)
    thread = Thread(
        "t_1",
        Page("PAGE", "Shop"),
        "Sami",
        True,
        "USER",
    )

    channel.send(thread, "ahla")

    assert posted == ["PAGE/messages"]
