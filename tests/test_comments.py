from app.channels.comments.channel import CommentsChannel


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
