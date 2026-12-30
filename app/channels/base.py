from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Page:
    id: str
    name: str


@dataclass(frozen=True)
class Entry:
    from_page: bool
    text: str
    time: int
    author: str = ""


@dataclass
class Thread:
    id: str
    page: Page
    title: str
    can_reply: bool
    reply_to: str
    entries: list[Entry] = field(default_factory=list)
    context: str = ""
    updated_time: int = 0
    preview: str = ""
    count: int = 0


class Channel(Protocol):
    name: str
    label: str
    closed_label: str
    max_text_length: int
    prompt: str
    tools: tuple

    def list_pages(self) -> list[Page]: ...

    def list_threads(self, page_id: str) -> list[Thread]: ...

    def get_thread(self, page_id: str, thread_id: str) -> Thread | None: ...

    def send(self, thread: Thread, text: str) -> None: ...

    def event_jobs(self, event: dict) -> list[Callable[[], None]]: ...


def to_history(thread: Thread, limit: int = 30) -> list[dict[str, str]]:
    return [
        {
            "role": "assistant" if entry.from_page else "user",
            "content": entry.text,
        }
        for entry in thread.entries
        if entry.text
    ][-limit:]


def system_prompt_for(channel: Channel, thread: Thread) -> str:
    if not thread.context:
        return channel.prompt
    return f"{channel.prompt}\n\n## Post\n\n{thread.context}"
