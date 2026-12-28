import threading
from pathlib import Path

from app.core.tokens import list_pages

PORTFOLIOS_FILE = Path(__file__).parent.parent.parent / "data" / "portfolios.txt"
_lock = threading.Lock()


def _read_portfolios() -> dict[str, str]:
    if not PORTFOLIOS_FILE.exists():
        return {}
    lines = PORTFOLIOS_FILE.read_text(encoding="utf-8").splitlines()
    return {line.split(" | ", 1)[0]: line for line in lines}


def save_portfolios(pages: list[dict]) -> None:
    """Store one `page_id | portfolio_id | portfolio_name` line per owned Page."""
    with _lock:
        lines = _read_portfolios()
        for page in pages:
            business = page.get("business")
            if not business:
                lines.pop(page["id"], None)
                continue
            name = " ".join(business["name"].replace("|", "/").split())
            lines[page["id"]] = f"{page['id']} | {business['id']} | {name}"

        PORTFOLIOS_FILE.parent.mkdir(exist_ok=True)
        temporary = PORTFOLIOS_FILE.with_suffix(".tmp")
        temporary.write_text(
            "".join(f"{line}\n" for line in lines.values()), encoding="utf-8"
        )
        temporary.replace(PORTFOLIOS_FILE)


def get_connections() -> list[dict]:
    """Group the connected Pages by business portfolio."""
    portfolios = _read_portfolios()
    groups: dict[str | None, dict] = {}
    for page in list_pages():
        line = portfolios.get(page["page_id"])
        portfolio_id, name = line.split(" | ", 2)[1:] if line else (None, "unknown")
        group = groups.setdefault(
            portfolio_id,
            {"portfolio_id": portfolio_id, "portfolio_name": name, "pages": []},
        )
        group["pages"].append(page)
    return list(groups.values())
