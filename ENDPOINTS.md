# Endpoints

| Method | Path | Called by | Role |
|---|---|---|---|
| GET | `/` | Business user | Shows the page with the login button. |
| GET | `/login` | Login button | Redirects to Facebook Login for Business. |
| GET | `/auth/callback` | Meta, after login | Gets the Page tokens, saves them and subscribes the Pages. |
| GET | `/webhook` | Meta, from the dashboard | Verifies the webhook URL. |
| GET | `/health` | You or monitoring | Returns `{"status": "ok"}`. |

## Login flow

1. `/login` stores a random `state` in a cookie for 10 minutes and redirects to Facebook.
2. The business user chooses which Pages to share.
3. Facebook redirects to `/auth/callback` with a `code` and the `state`.
4. The app checks the `state`, then exchanges the `code` for an access token.
5. It fetches the shared Pages and their tokens, and saves them in `data/tokens.txt`.
6. It subscribes each Page to the `messages` events.

`/auth/callback` must be set as `META_REDIRECT_URI` in `.env` and listed in
**Valid OAuth Redirect URIs** in the Meta app.

## Webhook verification

Meta calls `/webhook` with `hub.mode`, `hub.verify_token` and `hub.challenge`.
If the mode is `subscribe` and the token equals `META_VERIFY_TOKEN`, the app
returns the challenge. Otherwise it returns `403`.

## Not implemented yet

`POST /webhook`, which will receive the messages. Until then, Meta events get a
`405` response.
