# Endpoints

| Method | Path | Called by | Role |
|---|---|---|---|
| GET | `/` | Business user | Shows the login button and links to the views. |
| GET | `/login` | Login button | Redirects to Facebook Login for Business. |
| GET | `/auth/callback` | Meta, after login | Gets the login and Page tokens, saves them and subscribes the Pages. |
| GET | `/webhook` | Meta, from the dashboard | Verifies the webhook URL. |
| POST | `/webhook` | Meta, on each new event | Saves the event and replies to text messages. |
| GET | `/events` | You | Shows the saved events. |
| GET | `/events/view` | You | Shows the events as a list. |
| GET | `/messages` | You | Returns Messenger threads as JSON. |
| GET | `/messages/view` | You | Lists Messenger threads; each one opens the discussion. |
| GET | `/messages/view/{page_id}/{thread_id}` | You | Shows one Messenger discussion. |
| POST | `/messages/view/{page_id}/{thread_id}/preview` | Reply with agent button | Shows the agent's reply without sending it. |
| POST | `/messages/view/{page_id}/{thread_id}/send` | Send button | Sends the confirmed reply to the customer. |
| GET | `/comments` | You | Returns Page comment threads as JSON. |
| GET | `/comments/view` | You | Lists comments from recent Page posts. |
| GET | `/comments/view/{page_id}/{thread_id}` | You | Shows a comment and its replies with the post context. |
| POST | `/comments/view/{page_id}/{thread_id}/preview` | Reply with agent button | Shows a public comment reply without sending it. |
| POST | `/comments/view/{page_id}/{thread_id}/send` | Send button | Publishes the confirmed reply under the comment. |
| GET | `/connections` | You | Returns the connected business portfolios and Pages. |
| GET | `/connections/view` | You | Shows the portfolios and Pages. |
| GET | `/health` | You or monitoring | Returns `{"status": "ok"}`. |

## Browser views

Open `/` to see the counts of Pages, portfolios and events, and reach the Connections, Messages, Comments and Events
views through the navigation bar. Reload a view to see new data. These views have
no authentication.

## Login flow

1. `/login` stores a random `state` in a cookie for 10 minutes and redirects to Facebook.
2. The business user chooses which Pages to share.
3. Facebook redirects to `/auth/callback` with a `code` and the `state`.
4. The app checks the `state`, then exchanges the `code` for an access token.
5. It fetches the shared Pages and their tokens, and saves them in `data/tokens.txt`.
6. It saves the login token in `data/business_tokens.txt`, one
   `owner_id | portfolio_ids | token` line per login, and prints the token type
   and granted scopes (not the token) in the server terminal.
7. It saves the business portfolio of each Page in `data/portfolios.txt`. This
   needs the `business_management` permission in the Login for Business
   configuration; without it the login still works. With a system user token, a
   Page with no `business` field is listed under the portfolio that connected it
   (`client_business_id`), even if another portfolio owns the Page.
8. It subscribes each Page to the `messages` events.

`/auth/callback` must be set as `META_REDIRECT_URI` in `.env` and listed in
**Valid OAuth Redirect URIs** in the Meta app.

## Webhook verification

Meta calls `/webhook` with `hub.mode`, `hub.verify_token` and `hub.challenge`.
If the mode is `subscribe` and the token equals `META_VERIFY_TOKEN`, the app
returns the challenge. Otherwise it returns `403`.

## Webhook events

Meta sends each event to `POST /webhook`. The app checks the
`X-Hub-Signature-256` header against `META_APP_SECRET` and returns `403` if it
does not match. Otherwise it appends the event to `data/events.txt`, one JSON
object per line, and returns `200`.

Open `GET /events` to read the saved events (refresh to see new ones). It has no
authentication: anyone who knows the public URL can read the messages, so use it
for development only.

## Automatic replies

After returning `200`, the app sends each customer text message to the LLM set by
`LLM_API_URL`, `LLM_API_KEY` and `LLM_MODEL`, then sends the answer back from the
same Page. No reply is sent if one of these settings is empty. Each reply that
Meta accepts is appended to `data/replies.txt`.

Every request to the LLM, including **Reply with agent**, starts with a system
prompt: `prompts/messages.md`, the shared `prompts/product.md`, and the example
conversations in `prompts/tunisian_derja_sales_conversations.json`. Edit these
files to change what the agent sells and how it talks; no restart is needed.

- Echoes, non-text messages and repeated message IDs are ignored. The IDs are
  kept in memory, so they are forgotten on restart.
- An automatic reply uses the last 30 saved messages with that customer: what
  the app received and what it sent. Messages typed by hand in Facebook are not
  included.
- Customer messages are sent to the LLM provider.

## Messages

`GET /messages` fetches the Messenger conversations of every connected Page
from Facebook, the most recently active first (`updated_time` is in
milliseconds). It does not depend on the webhook, so it also works while the app
is unpublished. `can_reply` is `false` when Meta no longer accepts a reply. A
Page that cannot be read is listed in `errors`.

```json
{
  "threads": [
    {
      "page_id": "123",
      "thread_id": "t_789",
      "title": "Jane Doe",
      "updated_time": 1735689600000,
      "preview": "Hello",
      "count": 3,
      "can_reply": true
    }
  ],
  "errors": []
}
```

Open `GET /messages/view` to read the same data as a page (times are in the
server's local time). Reload it to see new messages. Like `/events`, these
endpoints have no authentication.

`/messages/view/{page_id}/{thread_id}` shows the last 30 messages of a
conversation, oldest first, with the Page's messages on the right.

**Reply with agent** sends the text of these messages to the LLM and shows its
answer. Nothing reaches the customer until you press **Send**, which sends
exactly that text from the Page as a real Messenger message. The button is
disabled when `can_reply` is `false`.

Like the other views, these pages have no authentication: while the app is
public, anyone who knows the URL can read the messages and send replies.

## Comments

`GET /comments` and `/comments/view` show top-level comments and their replies
from each Page's 10 most recent posts. Each comment opens a thread that includes
the post text as context. **Reply with agent** previews a public reply and does
not send it until you press **Send**. The app needs `pages_read_engagement`,
`pages_read_user_content` and `pages_manage_engagement` in the Login for
Business configuration; log in again after adding them.
These views have no authentication; anyone who knows the URL can read comments
and publish replies.

## Connections

`GET /connections` returns the connected Pages grouped by business portfolio,
without any token:

```json
[
  {
    "portfolio_id": "789",
    "portfolio_name": "My Business",
    "pages": [{"page_id": "123", "name": "My Page"}]
  }
]
```

Pages with no known portfolio are grouped under `"portfolio_id": null` and
`"portfolio_name": "unknown"`. Log in again to update the portfolios. Like
`/events`, this endpoint has no authentication.
