import secrets
from pathlib import Path
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.tokens import save_pages

STATE_COOKIE = "oauth_state"

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


def render_index(request: Request, status: str = "", status_code: int = 200):
    return templates.TemplateResponse(
        request, "index.html", {"status": status}, status_code=status_code
    )


def get_pages(user_token: str) -> list[dict]:
    pages = []
    url = f"https://graph.facebook.com/{settings.meta_graph_api_version}/me/accounts"
    params = {"fields": "id,name,access_token", "limit": 100}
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
        pages = get_pages(response.json()["access_token"])
    except httpx.HTTPStatusError as error:
        # Log the body only: the exception message contains the URL and its secrets.
        print(f"Meta request failed: {error.response.text}", flush=True)
        return render_index(request, "Connection failed.", 502)

    if pages:
        save_pages(pages)
        status = f"Connected {len(pages)} Page(s)."
    else:
        status = "Connected, but no Page was shared."

    page = render_index(request, status)
    page.delete_cookie(STATE_COOKIE)
    return page


@app.get("/health")
def health():
    return {"status": "ok"}
