from types import SimpleNamespace

from app.channels.base import Entry, Page, Thread, system_prompt_for, to_history


def test_history_maps_roles_and_skips_empty_text():
    thread = Thread(
        "t_1",
        Page("PAGE", "Shop"),
        "Sami",
        True,
        "USER",
        entries=[
            Entry(False, "salem", 1),
            Entry(True, "", 2),
            Entry(True, "ahla", 3),
        ],
    )

    assert to_history(thread) == [
        {"role": "user", "content": "salem"},
        {"role": "assistant", "content": "ahla"},
    ]


def test_context_is_appended_to_the_prompt():
    channel = SimpleNamespace(prompt="Sales prompt")
    thread = Thread("c_1", Page("PAGE", "Shop"), "Post", True, "c_1", context="Promo blender")
    empty = Thread("c_2", Page("PAGE", "Shop"), "Post", True, "c_2")

    assert system_prompt_for(channel, thread).endswith("## Post\n\nPromo blender")
    assert system_prompt_for(channel, empty) == channel.prompt
