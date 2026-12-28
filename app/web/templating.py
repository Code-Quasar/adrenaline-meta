from datetime import datetime
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.core.connections import get_connections
from app.core.events import list_events

templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")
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
