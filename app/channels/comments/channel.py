from collections.abc import Callable
from datetime import datetime

from app.channels.base import Entry, Page, Thread
from app.channels.comments.prompt import build_prompt
from app.core import graph
from app.core.graph import GraphError
from app.core.tokens import get_page_token, list_pages

COMMENT_FIELDS = (
    "message,"
    "comments.order(reverse_chronological).limit(50){"
    "from,message,created_time,can_comment,"
    "comments.order(reverse_chronological).limit(30){from,message,created_time}"
    "}"
)


def milliseconds(iso_time: str) -> int:
    return int(datetime.fromisoformat(iso_time).timestamp() * 1000)


def entry_from_comment(comment: dict, page_id: str) -> Entry:
    author = comment.get("from") or {}
    return Entry(
        from_page=author.get("id") == page_id,
        text=comment.get("message", ""),
        time=milliseconds(comment["created_time"]),
        author=author.get("name", "unknown"),
    )


class CommentsChannel:
    name = "comments"
    label = "Comments"
    closed_label = "replies closed"
    max_text_length = 8000
    prompt = build_prompt()
    tools = ()

    def list_pages(self) -> list[Page]:
        return [Page(page["page_id"], page["name"]) for page in list_pages()]

    def list_threads(self, page_id: str) -> list[Thread]:
        token = get_page_token(page_id)
        if not token:
            raise GraphError("No token for this Page.")
        body = graph.get(
            f"{page_id}/posts",
            token,
            {"fields": COMMENT_FIELDS, "limit": 10},
        )
        page_name = next(
            (page["name"] for page in list_pages() if page["page_id"] == page_id),
            page_id,
        )
        threads = []
        for post in body.get("data", []):
            for comment in post.get("comments", {}).get("data", []):
                root = entry_from_comment(comment, page_id)
                replies = [
                    entry_from_comment(reply, page_id)
                    for reply in comment.get("comments", {}).get("data", [])
                ]
                replies.sort(key=lambda entry: entry.time)
                entries = [root, *replies]
                author = comment.get("from") or {}
                threads.append(
                    Thread(
                        id=comment["id"],
                        page=Page(page_id, page_name),
                        title=author.get("name", "unknown"),
                        can_reply=comment.get("can_comment", False),
                        reply_to=comment["id"],
                        entries=entries,
                        context=post.get("message", ""),
                        updated_time=entries[-1].time,
                        preview=root.text,
                        count=len(entries),
                    )
                )
        threads.sort(key=lambda thread: thread.updated_time, reverse=True)
        return threads

    def get_thread(self, page_id: str, thread_id: str) -> Thread | None:
        return next(
            (
                thread
                for thread in self.list_threads(page_id)
                if thread.id == thread_id
            ),
            None,
        )

    def send(self, thread: Thread, text: str) -> None:
        token = get_page_token(thread.page.id)
        if not token:
            raise GraphError("No token for this Page.")
        graph.post(
            f"{thread.reply_to}/comments",
            token,
            json={"message": text[: self.max_text_length]},
        )

    def event_jobs(self, event: dict) -> list[Callable[[], None]]:
        return []
