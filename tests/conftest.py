import os

os.environ.update(
    {
        "META_APP_ID": "app",
        "META_APP_SECRET": "secret",
        "META_LOGIN_CONFIG_ID": "config",
        "META_REDIRECT_URI": "http://localhost:3000/auth/callback",
        "META_VERIFY_TOKEN": "verify",
        "META_GRAPH_API_VERSION": "v25.0",
        "LLM_API_URL": "",
        "LLM_API_KEY": "",
        "LLM_MODEL": "",
    }
)

import pytest

from app.channels.messages import auto_reply
from app.channels.messages import channel as messages
from app.core import connections, events, tokens


@pytest.fixture(autouse=True)
def data_files(tmp_path, monkeypatch):
    """Keep every test away from the real data/ directory."""
    for module, name in (
        (events, "EVENTS_FILE"),
        (events, "REPLIES_FILE"),
        (auto_reply, "REPLIES_FILE"),
        (tokens, "TOKENS_FILE"),
        (tokens, "BUSINESS_TOKENS_FILE"),
        (connections, "PORTFOLIOS_FILE"),
    ):
        monkeypatch.setattr(module, name, tmp_path / name.lower())
    messages.seen_message_ids.clear()
