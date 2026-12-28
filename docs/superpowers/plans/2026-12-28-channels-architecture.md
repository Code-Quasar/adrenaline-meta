# Channels Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Handle Messenger messages and Page comments through one modular structure, so each can later get its own tools and features.

**Architecture:** `core/` holds Meta, storage and LLM code, `auth/` holds Facebook login, and each channel in `channels/` implements one `Channel` interface. `web/` builds the same routes and templates for every channel, and `webhook.py` asks each channel what to do with an event.

**Tech Stack:** Python 3.15, FastAPI, Jinja2, httpx, openai, pytest

**Spec:** `docs/superpowers/specs/2026-12-28-channels-architecture-design.md`

## Global Constraints

- `channels/` and `auth/` use `core/`. `web/` and `webhook.py` use channels only through `Channel`. Channels never import each other.
- `/messages/...` and `/comments/...` share routes and templates. `/conversations...` is removed, without redirects.
- Comment replies are public, under the comment. Preview and manual send only.
- Comments come from the 10 most recent posts, without pagination.
- The comment prompt asks for short Tunisian derja, never asks for a phone number or address, and invites a private message. Product facts live in one file.
- A failed LLM call sends nothing. One Page failing does not hide the others.
- Never print tokens, secrets or httpx exception messages.
- Out of scope: order capture, human handoff, comment webhooks, tool calling.
- One commit per task, without a `Co-authored-by` trailer.
- Test command: `PYTHONPATH=. .venv/bin/python -m pytest -q`

## Review Focus

1. Sending after the 24-hour window (code 10) shows Meta's message, not "log in again" (Task 1).
2. A redelivered webhook produces one reply (Task 1).
3. A thread with no text does not call the LLM and says "There is no text to reply to." (Task 2).
4. A Page missing a permission is listed as an error while the others are shown (Task 2).
5. A comment without `from` shows as "unknown" (Task 3).

---

### Task 1: Shared code in `core/` and `auth/`

One Graph client; no behaviour change.

**Files:**
- Create: `app/core/{__init__,graph}.py`, `app/auth/{__init__,pages,routes}.py`, `app/web/{__init__,templating}.py`, `app/webhook.py`, `tests/{conftest,test_graph,test_webhook}.py`
- Move to `app/core/`: `config.py`, `events.py`, `tokens.py`, `connections.py`, `llm.py`
- Modify: `app/main.py`, `app/conversations.py`, `app/messenger.py`, `app/replies.py`, `requirements.txt` (add `pytest==9.2.0`)

**Interfaces:**
- Produces:
  - `core.graph.GraphError(message: str, code: int | None = None, subcode: int | None = None)` with property `missing_permission: bool`
  - `core.graph.get(path_or_url, token=None, params=None) -> dict`
  - `core.graph.post(path, token, params=None, json=None) -> dict`
  - `core.graph.get_all(path, token, params) -> list[dict]` (follows `paging.next`)
  - `core.tokens.page_names() -> dict`
  - `web.templating.templates`, `web.templating.render_index(request, status="", status_code=200)`
  - `auth.routes.router` (`/`, `/login`, `/auth/callback`), `webhook.router`

- [ ] **Step 1: Install pytest**

Run: `uv pip install --python .venv/bin/python pytest==9.2.0`, and add it to `requirements.txt`.

- [ ] **Step 2: Write the webhook test on the current code**

`tests/conftest.py` sets every required `Settings` environment variable before the app is imported (`meta_app_secret="secret"`, `llm_*` empty). An autouse fixture points `EVENTS_FILE`, `REPLIES_FILE`, `TOKENS_FILE`, `BUSINESS_TOKENS_FILE` and `PORTFOLIOS_FILE` at `tmp_path`.

`tests/test_webhook.py`:

```python
def test_redelivered_message_is_replied_once():
    # post the same signed message event twice
    assert first.text == second.text == "EVENT_RECEIVED"
    assert sends == [("PAGE", "USER", "ahla")]
```

Run the test command. Expected: PASS (it guards the refactor).

- [ ] **Step 3: Write the failing Graph tests**

`tests/test_graph.py`, with `httpx.request` faked:

```python
def test_permission_error_is_flagged():
    # Meta error code 200
    assert error.missing_permission

def test_closed_window_is_not_a_permission_error():
    # Meta error code 10, subcode 2018278 (also 2534022)
    assert not error.missing_permission
    assert str(error) == meta_message

def test_network_error_hides_the_url():
    # httpx raises ConnectError with the URL in its message
    assert str(error) == "ConnectError"
```

Run the test command. Expected: FAIL, no module `app.core.graph`.

- [ ] **Step 4: Move the modules and implement `core/graph.py`**

- `missing_permission` is true for code 10 or 200–299, except subcodes 2018278 and 2534022.
- The message is Meta's `error.message`, else `HTTP <status>`, else the exception type name.
- On a Meta error response, print `Meta request failed: <body>`.
- Every Graph call goes through this module; the OAuth exchange passes `token=None`.
- The `data/` and `prompts/` paths gain one `.parent`.
- `try_lookup` catches `GraphError`, `ValueError`, `KeyError`.
- The login callback maps `GraphError` to "Connection failed." with status 502.

- [ ] **Step 5: Verify**

Run the test command. Expected: all PASS.
Run: `PYTHONPATH=. .venv/bin/python -c "from app.main import app; print(sorted(app.openapi()['paths']))"` before and after the move. Expected: identical output.

- [ ] **Step 6: Commit** `refactor: move shared code into core/ and auth/`

---

### Task 2: `Channel` interface and the messages channel

**Files:**
- Create: `app/channels/{__init__,base}.py`, `app/channels/messages/{__init__,channel,auto_reply,prompt}.py`, `app/web/routes.py`, `tests/{test_base,test_messages,test_web}.py`
- Move: `app/templates/` to `app/web/templates/` (`conversations.html` becomes `threads.html`, `conversation.html` becomes `thread.html`)
- Delete: `app/conversations.py`, `app/messenger.py`, `app/replies.py`
- Modify: `app/main.py`, `app/webhook.py`, `app/core/llm.py`, `base.html`, `index.html`, `ENDPOINTS.md`

**Interfaces:**
- Consumes: Task 1.
- Produces, in `channels/base.py`:
  - frozen dataclass `Page(id: str, name: str)`
  - frozen dataclass `Entry(from_page: bool, text: str, time: int, author: str = "")`
  - dataclass `Thread(id, page: Page, title, can_reply, reply_to, entries=[], context="", updated_time=0, preview="", count=0)`
  - Protocol `Channel`: `name`, `label`, `closed_label`, `max_text_length`, `prompt`, `tools: tuple`; `list_threads(page_id)`, `get_thread(page_id, thread_id) -> Thread | None`, `send(thread, text)` (raises `GraphError`), `event_jobs(event) -> list[Callable[[], None]]`
  - `to_history(thread, limit=30)`, `system_prompt_for(channel, thread) -> str`
- Also produces: `channels.CHANNELS`, `core.llm.generate_reply(messages, system_prompt)`, `channels.messages.prompt.build_prompt() -> str` (the moved `system_prompt()`), `web.routes.channel_router(channel) -> APIRouter`

- [ ] **Step 1: Write the failing tests**

```python
# test_base.py
def test_history_maps_roles_and_skips_empty_text():
    # "salem" from the customer, "", "ahla" from the Page
    assert to_history(thread) == [
        {"role": "user", "content": "salem"},
        {"role": "assistant", "content": "ahla"},
    ]

def test_context_is_appended_to_the_prompt():
    assert system_prompt_for(channel, thread).endswith("## Post\n\nPromo blender")
    assert system_prompt_for(channel, thread_without_context) == channel.prompt

# test_messages.py
def test_conversation_becomes_a_thread():
    # get_thread("PAGE", "t_1")
    assert (thread.title, thread.reply_to) == ("Sami", "USER")
    assert [e.text for e in thread.entries] == ["salem", "ahla"]

def test_send_posts_to_the_page():
    assert posted_path == "PAGE/messages"

# test_web.py
def test_one_failing_page_keeps_the_others():
    html = client.get("/messages/view").text
    assert "Sami" in html and "Log in again" in html

def test_preview_without_text_does_not_call_the_llm():
    assert "There is no text to reply to." in response.text
    assert llm_calls == []

def test_send_redirects():
    assert response.status_code == 303

def test_failed_llm_preview_is_502():
    assert response.status_code == 502
    assert sends == []

def test_old_conversations_route_is_gone():
    assert client.get("/conversations/view").status_code == 404
```

Run the test command. Expected: the new tests FAIL.

- [ ] **Step 2: Implement `channels/base.py` and the messages channel**

- Messages: name `messages`, label "Messages", closed label "reply window closed", max length 2000, `tools = ()`, `reply_to` is the customer id.
- `system_prompt_for` appends `## Post\n\n{context}` at the end.
- Keep the current Graph fields, the participant check and the conversation id regex.
- `send_text(page_id, recipient_id, text)` (post, then save the reply) is used by both `send` and `auto_reply`.
- `event_jobs` calls `new_text_messages` immediately, so duplicates are dropped before the background work.

- [ ] **Step 3: Implement the web routes**

- `channel_router(channel)` has prefix `/{name}`: `GET ""` (JSON `{threads, errors}`, without entries), `GET /view`, `GET /view/{page_id}/{thread_id}`, `POST .../preview`, `POST .../send`. Register one per entry in `CHANNELS`.
- Move `/events*`, `/connections*` and `/health` to `web/routes.py`.
- Keep the current status codes and messages. A permission error appends " Log in again with Facebook to grant the missing permission."
- `templates.env.globals["channels"]` drives the navigation and the home card.
- `thread.html` shows the context, each entry's author and `closed_label`.
- `webhook.py` adds every channel's `event_jobs` to `background_tasks`.

- [ ] **Step 4: Verify** Run the test command. Expected: all PASS.

- [ ] **Step 5: Update `ENDPOINTS.md` and commit** `refactor: add Channel interface and messages channel`

---

### Task 3: List and view comments

**Files:**
- Create: `app/channels/comments/{__init__,channel}.py`, `tests/test_comments.py`
- Modify: `app/channels/__init__.py`, `app/web/routes.py`, `app/web/templates/thread.html`, `ENDPOINTS.md`

**Interfaces:**
- Consumes: `Channel`, `Thread`, `Entry`, `Page`, `channel_router` (Task 2); `core.graph` (Task 1).
- Produces: `CommentsChannel` with name `comments`, label "Comments", closed label "replies closed", max length 8000, `tools = ()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_comment_becomes_a_thread():
    assert (thread.context, thread.title, thread.can_reply) == ("Promo blender", "Sami", True)
    assert [(e.text, e.from_page) for e in thread.entries] == [
        ("b9adech?", False), ("49 د", True), ("ok", False),
    ]

def test_comment_without_author_is_unknown():
    assert thread.title == "unknown"

def test_unknown_comment_is_none():
    assert channel.get_thread("PAGE", "999_999") is None
```

Run the test command. Expected: FAIL.

- [ ] **Step 2: Implement `CommentsChannel`**

- Request `{page_id}/posts` with `limit=10` and fields `message,comments.order(reverse_chronological).limit(50){from,message,created_time,can_comment,comments.order(reverse_chronological).limit(30){from,message,created_time}}`.
- One thread per comment: `id` and `reply_to` are the comment id, `title` the commenter's name, `context` the post text.
- `entries` are the comment, then its replies oldest first. `from_page` is `from.id == page_id`.
- `can_reply` is `can_comment`; `updated_time` is the last entry's time. Threads are newest first.
- `get_thread` returns the match in `list_threads`, else `None`.
- Until Task 4, `prompt = ""`: the preview and send routes are registered only if `channel.prompt`, and `thread.html` hides the reply buttons.

- [ ] **Step 3: Verify** Run the test command. Expected: all PASS.

- [ ] **Step 4: Check against Meta**

Ask the user to confirm or add `pages_read_engagement`, `pages_read_user_content` and `pages_manage_engagement` in the Login for Business configuration, log in again, and open `/comments/view`. Expected: their post comments are listed.

- [ ] **Step 5: Update `ENDPOINTS.md` and commit** `feat: list and view Page comments`

---

### Task 4: Comment prompt, preview and send

**Files:**
- Create: `prompts/product.md`, `prompts/comments.md`, `app/channels/comments/prompt.py`
- Rename: `prompts/system_prompt.md` to `prompts/messages.md`
- Modify: `app/channels/comments/channel.py`, `app/channels/messages/prompt.py`, `app/web/routes.py`, `app/web/templates/thread.html`, `ENDPOINTS.md`
- Test: `tests/test_comments.py`

**Interfaces:**
- Consumes: Tasks 2 and 3.
- Produces: `channels.comments.prompt.build_prompt() -> str`

- [ ] **Step 1: Write the failing tests**

```python
def test_prompts_include_the_product_once():
    for prompt in (messages_prompt(), comments_prompt()):
        assert prompt.count("## Product") == 1
        assert "{{product}}" not in prompt

def test_comment_preview_uses_the_comment_prompt():
    # POST /comments/view/PAGE/1_2/preview
    assert "public comments" in system_prompt
    assert system_prompt.endswith("## Post\n\nPromo blender")

def test_comment_send_replies_under_the_comment():
    # send "ابعثلنا ميساج"
    assert posted == ("1_2/comments", {"message": "ابعثلنا ميساج"})
```

Run the test command. Expected: FAIL.

- [ ] **Step 2: Write the prompts**

Move the "## Product" section from `messages.md` into `product.md`. Both prompts have a `{{product}}` line that their `build_prompt` replaces. Comments get no example conversations.

`prompts/comments.md`:

```markdown
You answer public comments under the posts of a Tunisian online shop's Facebook Page.

{{product}}

## Rules

- Write in Tunisian derja, in one or two short sentences.
- Everyone can read your reply. Never ask for a name, phone number or address.
- To take an order, invite the customer to send the Page a private message.
- Only state facts written under Product.
- Reply to the last customer comment. Text only.
```

- [ ] **Step 3: Implement sending**

`CommentsChannel.prompt` comes from `build_prompt()`; `send` posts JSON `{"message": text}` to `{reply_to}/comments`. Remove Task 3's `channel.prompt` conditions.

- [ ] **Step 4: Verify** Run the test command. Expected: all PASS.

- [ ] **Step 5: Check against Meta**

Ask the user to preview and send one real comment reply. Expected: it appears publicly under the comment.

- [ ] **Step 6: Update `ENDPOINTS.md` and commit** `feat: reply to Page comments with the agent`
