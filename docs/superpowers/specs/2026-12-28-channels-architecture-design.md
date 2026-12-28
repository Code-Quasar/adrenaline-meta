# Modular channels: Messenger messages and Page comments

## Purpose

Organize the code so that Messenger messages and Page comments are separate
modules, each able to gain its own tools (order capture, human handoff) and
features later without changing the other.

## Scope

In scope:

- Restructure the current code around a common `Channel` interface.
- Move the Messenger features into a `messages` channel.
- Add a `comments` channel: list comment threads, open one, preview the agent
  reply, send it after confirmation.

Out of scope: order capture, human handoff, comment auto-reply, comment
webhooks and LLM tool calling. Tools need their own design, which must first
check that the model (`Qwen/Qwen3-32B`) supports tool calling.

## Layout

```
app/
  main.py        creates the app and plugs in the routers
  core/          config, Graph client, storage (tokens, events, connections), LLM
  auth/          Facebook login
  webhook.py     receives events and passes them to the channels
  channels/
    base.py      Thread, Entry, Channel
    messages/    channel, auto-reply, prompt
    comments/    channel, prompt
  web/           shared routes and templates
```

A registry lists the available channels. Shared routes and the webhook find
channels through it.

Dependencies go one way: `channels` and `auth` use `core`; `web` and
`webhook.py` use `channels` through the `Channel` interface. One channel never
imports another.

## Common model

`Thread`: id, page, title, optional context, `can_reply`, and a list of
`Entry`. `Entry`: whether it comes from the Page or the customer, text, time.

| | Messages | Comments |
|---|---|---|
| Thread | one conversation | one top-level comment and its replies |
| Context | none | the post text |

## Channel interface

Each channel provides:

- `list_threads(page_id)`
- `get_thread(page_id, thread_id)`
- `send(thread, text)`
- `prompt`
- `tools` (empty for now)

Shared code turns a `Thread` into the LLM history, so preview and send work the
same way for both channels.

## URLs

`/messages/...` and `/comments/...` use the same routes and templates. The
`/conversations...` URLs are removed, with no redirects.

## Data flow

1. The list page calls `list_threads` for each connected Page.
2. Opening a thread calls `get_thread`.
3. Preview sends the thread history and the channel prompt to the LLM. The
   thread context, when present, is added to the prompt.
4. Send posts the confirmed text:
   - messages: `POST /{page_id}/messages`
   - comments: `POST /{comment_id}/comments`, a public reply under the comment

The webhook passes each event to the channels. `messages` auto-replies exactly
as it does today. `comments` ignores events for now.

## Comments channel

- A list shows the top-level comments, with their replies, of the Page's 10 most
  recent posts. There is no pagination.
- `can_reply` comes from Meta's `can_comment` field.

## Prompts

The comment prompt is a new, short, public-reply prompt in Tunisian derja. It
never asks for a phone number or address in public; it invites the customer to
write in private. Product facts are written once and shared with the messages
prompt.

## Permissions

Comments need more Page permissions: `pages_read_engagement`,
`pages_read_user_content` and `pages_manage_engagement`. Confirm the names in
the app dashboard, add them to the Login for Business configuration, then log in
again.

## Errors

Same behaviour as today:

- Graph errors are shown on the page.
- A missing permission shows a message asking to log in again.
- A failure on one Page does not hide the other Pages.
- A failed LLM call sends nothing.

## Testing

Add `pytest` with a few tests that fake Graph and the LLM:

- Graph data becomes threads, for both channels.
- A thread becomes the expected LLM history.
- The send endpoint works for each channel.
- The webhook still auto-replies to messages.

## Commits

One commit per step:

1. Move code into `core/` and `auth/` with one shared Graph client. No behaviour
   change.
2. Add the `Channel` interface and the `messages` channel. URLs become
   `/messages`. Add tests and update `ENDPOINTS.md`.
3. Add the `comments` channel: list and view threads.
4. Add the comment prompt, preview and send.
