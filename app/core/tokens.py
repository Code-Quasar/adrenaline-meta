import os
import threading
from pathlib import Path

TOKENS_FILE = Path(__file__).parent.parent.parent / "data" / "tokens.txt"
BUSINESS_TOKENS_FILE = TOKENS_FILE.with_name("business_tokens.txt")
_lock = threading.Lock()


def _clean(text: str) -> str:
    return " ".join(text.replace("|", "/").split())


def _save_lines(path: Path, new_lines: dict[str, str]) -> None:
    """Add or replace lines, identified by their first field."""
    with _lock:
        lines = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                lines[line.split(" | ", 1)[0]] = line
        lines.update(new_lines)

        path.parent.mkdir(exist_ok=True)
        temporary = path.with_suffix(".tmp")
        # Owner-only permissions: the file holds secrets.
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write("".join(f"{line}\n" for line in lines.values()))
        temporary.replace(path)


def save_pages(pages: list[dict]) -> None:
    """Store one `page_id | page_name | page_token` line per Page."""
    _save_lines(
        TOKENS_FILE,
        {
            page["id"]: f"{page['id']} | {_clean(page['name'])} | {page['access_token']}"
            for page in pages
        },
    )


def save_business_token(owner_id: str, portfolios: list[dict], token: str) -> None:
    """Store one `owner_id | portfolio_ids | token` line per login identity."""
    ids = ",".join(portfolio["id"] for portfolio in portfolios) or "unknown"
    _save_lines(
        BUSINESS_TOKENS_FILE, {owner_id: f"{owner_id} | {_clean(ids)} | {token}"}
    )


def get_page_token(page_id: str) -> str | None:
    if not TOKENS_FILE.exists():
        return None
    for line in TOKENS_FILE.read_text(encoding="utf-8").splitlines():
        parts = line.split(" | ")
        if len(parts) == 3 and parts[0] == page_id:
            return parts[2]
    return None


def list_pages() -> list[dict]:
    """Return the connected Pages without their tokens."""
    if not TOKENS_FILE.exists():
        return []
    lines = TOKENS_FILE.read_text(encoding="utf-8").splitlines()
    return [
        {"page_id": parts[0], "name": parts[1]}
        for parts in (line.split(" | ") for line in lines)
        if len(parts) == 3
    ]


def page_names() -> dict[str, str]:
    return {page["page_id"]: page["name"] for page in list_pages()}
