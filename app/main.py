import hashlib
import hmac
import json
import secrets
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode

import httpx
from fastapi import BackgroundTasks, Body, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.connections import get_connections, save_portfolios
from app.conversations import GraphError, get_conversation, get_conversations
from app.events import list_events, read_events, save_event, save_reply
from app.llm import generate_reply
from app.messenger import MAX_TEXT_LENGTH, send_error
from app.replies import new_text_messages, reply_to_message
from app.tokens import list_pages, save_business_token, save_pages

STATE_COOKIE = "oauth_state"

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["datetime"] = lambda ms: (
    f"{datetime.fromtimestamp(ms / 1000):%Y-%m-%d %H:%M}"
)


def render_index(request: Request, status: str = "", status_code: int = 200):
    connections = get_connections()
    counts = {
        "pages": sum(len(group["pages"]) for group in connections),
        "portfolios": len(connections),
        "events": len(list_events()),
    }
    return templates.TemplateResponse(
        request,
        "index.html",
        {"status": status, "counts": counts},
        status_code=status_code,
    )


def page_names() -> dict[str, str]:
    return {page["page_id"]: page["name"] for page in list_pages()}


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


def graph_get(path: str, token: str, **params) -> dict:
    response = httpx.get(
        f"https://graph.facebook.com/{settings.meta_graph_api_version}/{path}",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
    )
    response.raise_for_status()
    return response.json()


def try_lookup(label: str, lookup):
    """Run an optional Graph lookup: return None instead of failing the login."""
    try:
        return lookup()
    except httpx.HTTPStatusError as error:
        print(f"{label} failed: {error.response.text}", flush=True)
    except (httpx.HTTPError, ValueError, KeyError) as error:
        # The message may contain a URL with the token.
        print(f"{label} failed: {type(error).__name__}", flush=True)
    return None


def save_login_token(user_token: str) -> dict | None:
    """Save the business login token.

    Return the portfolio that connected, if it is a system user token.
    """
    info = try_lookup(
        "Token inspection",
        lambda: graph_get(
            "debug_token",
            f"{settings.meta_app_id}|{settings.meta_app_secret}",
            input_token=user_token,
        )["data"],
    ) or {}
    token_type = info.get("type", "unknown")
    scopes = ", ".join(info.get("scopes", [])) or "unknown"
    print(f"Login token type: {token_type}, scopes: {scopes}", flush=True)

    client_portfolio = None
    if token_type == "SYSTEM_USER":
        business_id = try_lookup(
            "Portfolio ID lookup",
            lambda: graph_get("me", user_token, fields="client_business_id")[
                "client_business_id"
            ],
        )
        if business_id:
            # The name needs the business_management permission.
            client_portfolio = try_lookup(
                "Portfolio name lookup",
                lambda: graph_get(business_id, user_token, fields="id,name"),
            ) or {"id": business_id, "name": "unknown"}
        portfolios = [client_portfolio] if client_portfolio else []
    else:
        portfolios = (
            try_lookup(
                "Portfolio list lookup",
                lambda: graph_get("me/businesses", user_token, fields="id,name")["data"],
            )
            or []
        )

    owner_id = info.get("user_id") or hashlib.sha256(user_token.encode()).hexdigest()
    save_business_token(owner_id, portfolios, user_token)
    return client_portfolio


def fetch_portfolios(
    user_token: str, pages: list[dict], client_portfolio: dict | None
) -> None:
    """Save which business portfolio each Page belongs to."""
    # Needs the business_management permission.
    owners = try_lookup(
        "Portfolio lookup", lambda: get_pages(user_token, fields="id,business")
    )
    if client_portfolio:
        owners = [
            {"id": page["id"], "business": page.get("business") or client_portfolio}
            for page in owners or pages
        ]
    if owners:
        save_portfolios(owners)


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

    client_portfolio = save_login_token(user_token)

    if pages:
        save_pages(pages)
        fetch_portfolios(user_token, pages, client_portfolio)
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


@app.get("/events/view")
def view_events(request: Request):
    return templates.TemplateResponse(
        request, "events.html", {"events": list_events(), "page_names": page_names()}
    )


@app.get("/conversations")
def show_conversations():
    conversations, errors = get_conversations()
    return {"conversations": conversations, "errors": errors}


@app.get("/conversations/view")
def view_conversations(request: Request):
    conversations, errors = get_conversations()
    return templates.TemplateResponse(
        request,
        "conversations.html",
        {
            "conversations": conversations,
            "errors": errors,
            "page_names": page_names(),
        },
    )


def load_conversation(
    page_id: str, conversation_id: str
) -> tuple[dict | None, str | None, int]:
    """Return (conversation, error, status code)."""
    try:
        conversation = get_conversation(page_id, conversation_id)
    except GraphError as failure:
        return None, str(failure), 502
    if not conversation:
        return None, "Conversation not found.", 404
    return conversation, None, 200


def render_conversation(
    request: Request,
    conversation: dict | None,
    error: str | None,
    status_code: int,
    draft: str | None = None,
):
    return templates.TemplateResponse(
        request,
        "conversation.html",
        {
            "conversation": conversation,
            "error": error,
            "draft": draft,
            "page_names": page_names(),
        },
        status_code=status_code,
    )


@app.get("/conversations/view/{page_id}/{conversation_id}")
def view_conversation(request: Request, page_id: str, conversation_id: str):
    return render_conversation(request, *load_conversation(page_id, conversation_id))


@app.post("/conversations/view/{page_id}/{conversation_id}/preview")
def preview_reply(request: Request, page_id: str, conversation_id: str):
    """Show what the agent would answer, without sending it."""
    conversation, error, status_code = load_conversation(page_id, conversation_id)
    draft = None
    if conversation:
        history = [
            {
                "role": "assistant" if message["from_page"] else "user",
                "content": message["text"],
            }
            for message in conversation["messages"]
            if message["text"]
        ]
        reply = generate_reply(history) if history else None
        if reply:
            draft = reply[:MAX_TEXT_LENGTH]
        else:
            error, status_code = "The agent could not generate a reply.", 502
    return render_conversation(request, conversation, error, status_code, draft)


@app.post("/conversations/view/{page_id}/{conversation_id}/send")
def send_reply(
    request: Request, page_id: str, conversation_id: str, body: bytes = Body()
):
    """Send the previewed reply to the customer from the Page."""
    conversation, error, status_code = load_conversation(page_id, conversation_id)
    text = parse_qs(body.decode()).get("text", [""])[0]
    # Forms submit line breaks as CRLF.
    text = text.replace("\r\n", "\n").strip()
    if conversation:
        if text:
            error = send_error(page_id, conversation["user_id"], text)
        else:
            error = "There is no reply to send."
        if not error:
            save_reply(page_id, conversation["user_id"], text[:MAX_TEXT_LENGTH])
            # Redirect so that reloading the page does not send again.
            return RedirectResponse(
                request.url_for(
                    "view_conversation",
                    page_id=page_id,
                    conversation_id=conversation_id,
                ).path,
                303,
            )
        status_code = 502
    return render_conversation(request, conversation, error, status_code, text or None)


@app.get("/connections")
def show_connections():
    return get_connections()


@app.get("/connections/view")
def view_connections(request: Request):
    return templates.TemplateResponse(
        request, "connections.html", {"connections": get_connections()}
    )


@app.get("/health")
def health():
    return {"status": "ok"}
