from app.channels import CHANNELS
from app.channels.base import Entry, Page, Thread
from app.channels.comments.channel import CommentsChannel
from app.channels.comments.prompt import build_prompt as comments_prompt
from app.channels.messages.prompt import build_prompt as messages_prompt

comments_channel = CHANNELS[1]


def graph_post():
    return {
        "id": "POST",
        "message": "Promo blender",
        "comments": {
            "data": [
                {
                    "id": "c_1",
                    "from": {"id": "USER", "name": "Sami"},
                    "message": "b9adech?",
                    "created_time": "2026-01-01T00:00:00+0000",
                    "can_comment": True,
                    "comments": {
                        "data": [
                            {
                                "from": {"id": "PAGE", "name": "Shop"},
                                "message": "49 د",
                                "created_time": "2026-01-02T00:00:00+0000",
                            },
                            {
                                "from": {"id": "USER", "name": "Sami"},
                                "message": "ok",
                                "created_time": "2026-01-03T00:00:00+0000",
                            },
                        ]
                    },
                }
            ]
        },
    }


def test_comment_becomes_a_thread(monkeypatch):
    channel = CommentsChannel()
    monkeypatch.setattr("app.channels.comments.channel.get_page_token", lambda page_id: "token")
    monkeypatch.setattr(
        "app.channels.comments.channel.graph.get",
        lambda *args, **kwargs: {"data": [graph_post()]},
    )
    monkeypatch.setattr(
        "app.channels.comments.channel.list_pages",
        lambda: [{"page_id": "PAGE", "name": "Shop"}],
    )

    thread = channel.get_thread("PAGE", "c_1")

    assert (thread.context, thread.title, thread.can_reply) == (
        "Promo blender",
        "Sami",
        True,
    )
    assert [(entry.text, entry.from_page) for entry in thread.entries] == [
        ("b9adech?", False),
        ("49 د", True),
        ("ok", False),
    ]


def test_comment_without_author_is_unknown(monkeypatch):
    channel = CommentsChannel()
    post = graph_post()
    comment = post["comments"]["data"][0]
    comment["from"] = {}
    monkeypatch.setattr("app.channels.comments.channel.get_page_token", lambda page_id: "token")
    monkeypatch.setattr(
        "app.channels.comments.channel.graph.get",
        lambda *args, **kwargs: {"data": [post]},
    )
    monkeypatch.setattr(
        "app.channels.comments.channel.list_pages",
        lambda: [{"page_id": "PAGE", "name": "Shop"}],
    )

    thread = channel.get_thread("PAGE", "c_1")

    assert thread.title == "unknown"


def test_unknown_comment_is_none(monkeypatch):
    channel = CommentsChannel()
    monkeypatch.setattr("app.channels.comments.channel.get_page_token", lambda page_id: "token")
    monkeypatch.setattr(
        "app.channels.comments.channel.graph.get",
        lambda *args, **kwargs: {"data": []},
    )
    monkeypatch.setattr(
        "app.channels.comments.channel.list_pages",
        lambda: [{"page_id": "PAGE", "name": "Shop"}],
    )

    assert channel.get_thread("PAGE", "999_999") is None


def test_prompts_include_the_product_once():
    for prompt in (messages_prompt(), comments_prompt()):
        assert prompt.count("## Product") == 1
        assert "{{product}}" not in prompt


def test_comment_preview_uses_the_comment_prompt(monkeypatch):
    thread = Thread(
        "1_2",
        Page("PAGE", "Shop"),
        "Sami",
        True,
        "1_2",
        entries=[Entry(False, "b9adech?", 1)],
        context="Promo blender",
    )
    prompts = []
    monkeypatch.setattr(comments_channel, "get_thread", lambda *args: thread)
    monkeypatch.setattr(
        "app.web.routes.generate_reply",
        lambda history, system_prompt: prompts.append(system_prompt) or "reply",
    )

    from fastapi.testclient import TestClient

    from app.main import app

    response = TestClient(app).post("/comments/view/PAGE/1_2/preview")

    assert response.status_code == 200
    assert "public comments" in prompts[0]
    assert prompts[0].endswith("## Post\n\nPromo blender")


def test_comment_send_replies_under_the_comment(monkeypatch):
    from fastapi.testclient import TestClient

    from app.channels.comments import channel as comments_module
    from app.main import app

    posted = []
    monkeypatch.setattr(comments_module, "get_page_token", lambda page_id: "token")
    monkeypatch.setattr(
        comments_module.graph,
        "post",
        lambda path, token, **kwargs: posted.append((path, kwargs["json"])),
    )
    thread = Thread("1_2", Page("PAGE", "Shop"), "Sami", True, "1_2")
    monkeypatch.setattr(comments_channel, "get_thread", lambda *args: thread)

    response = TestClient(app).post(
        "/comments/view/PAGE/1_2/send",
        data={"text": "ابعثلنا ميساج"},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert posted == [("1_2/comments", {"message": "ابعثلنا ميساج"})]
