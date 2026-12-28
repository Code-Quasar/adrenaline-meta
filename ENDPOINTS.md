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
| GET | `/conversations` | You | Returns the conversations as JSON. |
| GET | `/conversations/view` | You | Shows the conversations as a chat page. |
| GET | `/connections` | You | Returns the connected business portfolios and Pages. |
| GET | `/connections/view` | You | Shows the portfolios and Pages. |
| GET | `/health` | You or monitoring | Returns `{"status": "ok"}`. |

## Browser views

Open `/` to see the counts and reach the Connections, Conversations and Events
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

- Echoes, non-text messages and repeated message IDs are ignored. The IDs are
  kept in memory, so they are forgotten on restart.
- There is no conversation history: each message is answered on its own.
- Customer messages are sent to the LLM provider.

## Conversations

`GET /conversations` combines the saved events and replies. It returns one
conversation per Page and user, the most recently active first, with the messages
oldest first (`time` is in milliseconds):

```json
[
  {
    "page_id": "123",
    "user_id": "456",
    "messages": [
      {"from": "user", "text": "Hello", "time": 1735689600000},
      {"from": "agent", "text": "Hi, how can I help?", "time": 1735689602000}
    ]
  }
]
```

Open `GET /conversations/view` to read the same data as a chat page (times are in
the server's local time). Reload it to see new messages.

Only text messages are included. Like `/events`, these endpoints have no
authentication.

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
