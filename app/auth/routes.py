import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.auth.pages import fetch_portfolios, get_pages, save_login_token, subscribe_page
from app.core import graph
from app.core.config import settings
from app.core.graph import GraphError
from app.core.tokens import save_pages
from app.web.templating import render_index

STATE_COOKIE = "oauth_state"

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    return render_index(request)


@router.get("/login")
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


@router.get("/auth/callback", response_class=HTMLResponse)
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
        user_token = graph.get(
            "oauth/access_token",
            params={
                "client_id": settings.meta_app_id,
                "client_secret": settings.meta_app_secret,
                "redirect_uri": settings.meta_redirect_uri,
                "code": code,
            },
        )["access_token"]
        pages = get_pages(user_token)
    except GraphError:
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
