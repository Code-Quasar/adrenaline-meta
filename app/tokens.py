import os
import threading
from pathlib import Path

TOKENS_FILE = Path(__file__).parent.parent / "data" / "tokens.txt"
_lock = threading.Lock()


def save_pages(pages: list[dict]) -> None:
    """Store one `page_id | page_name | page_token` line per Page."""
    with _lock:
        lines = {}
        if TOKENS_FILE.exists():
            for line in TOKENS_FILE.read_text(encoding="utf-8").splitlines():
                lines[line.split(" | ", 1)[0]] = line
        for page in pages:
            name = " ".join(page["name"].replace("|", "/").split())
            lines[page["id"]] = f"{page['id']} | {name} | {page['access_token']}"

        TOKENS_FILE.parent.mkdir(exist_ok=True)
        temporary = TOKENS_FILE.with_suffix(".tmp")
        # Owner-only permissions: the file holds secrets.
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write("".join(f"{line}\n" for line in lines.values()))
        temporary.replace(TOKENS_FILE)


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
