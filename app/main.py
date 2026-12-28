import hashlib
import hmac
import json
import secrets
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import httpx
from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.connections import get_connections, save_portfolios
from app.conversations import get_conversations
from app.events import read_events, save_event
from app.replies import new_text_messages, reply_to_message
from app.tokens import save_pages

STATE_COOKIE = "oauth_state"

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["datetime"] = lambda ms: (
    f"{datetime.fromtimestamp(ms / 1000):%Y-%m-%d %H:%M}"
)


def render_index(request: Request, status: str = "", status_code: int = 200):
    return templates.TemplateResponse(
        request, "index.html", {"status": status}, status_code=status_code
    )


def get_pages(user_token: str, fields: str = "id,name,access_token") -> list[dict]:
    pages = []
    url = f"https://graph.facebook.com/{settings.meta_graph_api_version}/me/accounts"
    params = {"fields": fields, "limit": 100}
    while url:
        response = httpx.get(
            url, params=params, headers={"Authorization": f"Bearer {user_token}"}
        )
        response.raise_for_status()
        body = response.json()
        pages += body["data"]
        # The "next" URL already carries the query parameters.
        url, params = body.get("paging", {}).get("next"), None
    return pages


def subscribe_page(page: dict) -> bool:
    """Make Meta send this Page's messages to the app's webhook."""
    response = httpx.post(
        f"https://graph.facebook.com/{settings.meta_graph_api_version}/{page['id']}/subscribed_apps",
        params={"subscribed_fields": "messages"},
        headers={"Authorization": f"Bearer {page['access_token']}"},
    )
    if response.is_error:
        print(f"Subscription of Page {page['id']} failed: {response.text}", flush=True)
    return response.is_success


def fetch_portfolios(user_token: str) -> None:
    """Save which business portfolio owns each Page, without failing the login."""
    try:
        save_portfolios(get_pages(user_token, fields="id,business"))
    except httpx.HTTPStatusError as error:
        # Needs the business_management permission.
        print(f"Portfolio lookup failed: {error.response.text}", flush=True)
    except httpx.HTTPError as error:
        # The message may contain a URL with the token.
        print(f"Portfolio lookup failed: {type(error).__name__}", flush=True)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return render_index(request)


@app.get("/login")
def login():
    state = secrets.token_urlsafe(32)
    query = urlencode(
        {
            "client_id": settings.meta_app_id,
            "redirect_uri": settings.meta_redirect_uri,
            "config_id": settings.meta_login_config_id,
            "response_type": "code",
            "override_default_response_type": "true",
            "state": state,
        }
    )
    response = RedirectResponse(
        f"https://www.facebook.com/{settings.meta_graph_api_version}/dialog/oauth?{query}"
    )
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=600,
        httponly=True,
        secure=settings.meta_redirect_uri.startswith("https://"),
        samesite="lax",
    )
    return response


@app.get("/auth/callback", response_class=HTMLResponse)
def auth_callback(
    request: Request, code: str | None = None, state: str | None = None
):
    expected_state = request.cookies.get(STATE_COOKIE)
    if (
        not state
        or not expected_state
        or not secrets.compare_digest(state.encode(), expected_state.encode())
    ):
        return render_index(request, "Login expired or invalid, try again.", 400)
    if not code:
        return render_index(request, "Not connected.")

    try:
        response = httpx.get(
            f"https://graph.facebook.com/{settings.meta_graph_api_version}/oauth/access_token",
            params={
                "client_id": settings.meta_app_id,
                "client_secret": settings.meta_app_secret,
                "redirect_uri": settings.meta_redirect_uri,
                "code": code,
            },
        )
        response.raise_for_status()
        user_token = response.json()["access_token"]
        pages = get_pages(user_token)
    except httpx.HTTPStatusError as error:
        # Log the body only: the exception message contains the URL and its secrets.
        print(f"Meta request failed: {error.response.text}", flush=True)
        return render_index(request, "Connection failed.", 502)

    if pages:
        save_pages(pages)
        fetch_portfolios(user_token)
        status = f"Connected {len(pages)} Page(s)."
        failed = [page["name"] for page in pages if not subscribe_page(page)]
        if failed:
            status += f" But webhook subscription failed for: {', '.join(failed)}."
    else:
        status = "Connected, but no Page was shared."

    page = render_index(request, status)
    page.delete_cookie(STATE_COOKIE)
    return page


@app.get("/webhook")
def verify_webhook(
    mode: str = Query("", alias="hub.mode"),
    verify_token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
):
    token_matches = secrets.compare_digest(
        verify_token.encode(), settings.meta_verify_token.encode()
    )
    if mode != "subscribe" or not token_matches:
        return PlainTextResponse("Verification failed.", 403)
    return PlainTextResponse(challenge)


@app.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    body = await request.body()
    # Meta signs the raw body with the app secret.
    expected = "sha256=" + hmac.new(
        settings.meta_app_secret.encode(), body, hashlib.sha256
    ).hexdigest()
    signature = request.headers.get("X-Hub-Signature-256", "")
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        return PlainTextResponse("Invalid signature.", 403)
    event = json.loads(body)
    save_event(event)
    # Reply after responding: Meta expects a fast 200.
    for message in new_text_messages(event):
        background_tasks.add_task(reply_to_message, *message)
    return PlainTextResponse("EVENT_RECEIVED")


@app.get("/events")
def show_events():
    return PlainTextResponse(read_events() or "No events yet.")


@app.get("/conversations")
def show_conversations():
    return get_conversations()


@app.get("/conversations/view")
def view_conversations(request: Request):
    return templates.TemplateResponse(
        request, "conversations.html", {"conversations": get_conversations()}
    )


@app.get("/connections")
def show_connections():
    return get_connections()


@app.get("/health")
def health():
    return {"status": "ok"}
