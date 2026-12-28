import hashlib

from app.core import graph
from app.core.config import settings
from app.core.connections import save_portfolios
from app.core.graph import GraphError
from app.core.tokens import save_business_token


def get_pages(user_token: str, fields: str = "id,name,access_token") -> list[dict]:
    return graph.get_all("me/accounts", user_token, {"fields": fields, "limit": 100})


def subscribe_page(page: dict) -> bool:
    try:
        graph.post(
            f"{page['id']}/subscribed_apps",
            page["access_token"],
            params={"subscribed_fields": "messages"},
        )
    except GraphError as error:
        print(f"Subscription of Page {page['id']} failed: {error}")
        return False
    return True


def try_lookup(label: str, lookup):
    try:
        return lookup()
    except (GraphError, ValueError, KeyError) as error:
        print(f"{label} failed: {error}")
        return None


def save_login_token(user_token: str) -> dict | None:
    """Save the business login token.

    Return the portfolio that connected, if it is a system user token.
    """
    info = try_lookup(
        "Token inspection",
        lambda: graph.get(
            "debug_token",
            f"{settings.meta_app_id}|{settings.meta_app_secret}",
            {"input_token": user_token},
        )["data"],
    ) or {}
    token_type = info.get("type", "unknown")
    scopes = ", ".join(info.get("scopes", [])) or "unknown"
    print(f"Login token type: {token_type}, scopes: {scopes}", flush=True)

    client_portfolio = None
    if token_type == "SYSTEM_USER":
        business_id = try_lookup(
            "Portfolio ID lookup",
            lambda: graph.get("me", user_token, {"fields": "client_business_id"})[
                "client_business_id"
            ],
        )
        if business_id:
            # The name needs the business_management permission.
            client_portfolio = try_lookup(
                "Portfolio name lookup",
                lambda: graph.get(business_id, user_token, {"fields": "id,name"}),
            ) or {"id": business_id, "name": "unknown"}
        portfolios = [client_portfolio] if client_portfolio else []
    else:
        portfolios = (
            try_lookup(
                "Portfolio list lookup",
                lambda: graph.get("me/businesses", user_token, {"fields": "id,name"})["data"],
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
