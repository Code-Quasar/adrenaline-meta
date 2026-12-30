from urllib.parse import parse_qs

from fastapi import APIRouter, Body, Request
from fastapi.responses import PlainTextResponse, RedirectResponse

from app.channels import CHANNELS
from app.channels.base import Channel, Thread, system_prompt_for, to_history
from app.core.connections import get_connections
from app.core.events import list_events, read_events
from app.core.graph import GraphError
from app.core.llm import generate_reply
from app.core.tokens import page_names
from app.web.templating import templates

router = APIRouter()
templates.env.globals["channels"] = CHANNELS


def _permission_message(error: GraphError) -> str:
    message = str(error)
    if error.missing_permission:
        message += " Log in again with Facebook to grant the missing permission."
    return message


def _threads(channel: Channel) -> tuple[list[Thread], list[dict]]:
    threads, errors = [], []
    for page in channel.list_pages():
        try:
            threads.extend(channel.list_threads(page.id))
        except GraphError as error:
            errors.append(
                {"page_id": page.id, "error": _permission_message(error)}
            )
    threads.sort(key=lambda thread: thread.updated_time, reverse=True)
    return threads, errors


def channel_router(channel: Channel) -> APIRouter:
    channel_routes = APIRouter(prefix=f"/{channel.name}")

    @channel_routes.get("")
    def list_channel_threads():
        threads, errors = _threads(channel)
        return {
            "threads": [
                {
                    "page_id": thread.page.id,
                    "thread_id": thread.id,
                    "title": thread.title,
                    "can_reply": thread.can_reply,
                    "updated_time": thread.updated_time,
                    "preview": thread.preview,
                    "count": thread.count,
                }
                for thread in threads
            ],
            "errors": errors,
        }

    @channel_routes.get("/view")
    def view_channel_threads(request: Request):
        threads, errors = _threads(channel)
        return templates.TemplateResponse(
            request,
            "threads.html",
            {
                "threads": threads,
                "errors": errors,
                "page_names": page_names(),
                "channel": channel,
            },
        )

    def load_thread(
        page_id: str, thread_id: str
    ) -> tuple[Thread | None, str | None, int]:
        try:
            current = channel.get_thread(page_id, thread_id)
        except GraphError as error:
            return None, _permission_message(error), 502
        if current is None:
            return None, "Thread not found.", 404
        return current, None, 200

    def render_thread(
        request: Request,
        current: Thread | None,
        error: str | None,
        status_code: int,
        draft: str | None = None,
    ):
        return templates.TemplateResponse(
            request,
            "thread.html",
            {
                "thread": current,
                "error": error,
                "draft": draft,
                "channel": channel,
                "page_names": page_names(),
            },
            status_code=status_code,
        )

    @channel_routes.get("/view/{page_id}/{thread_id}")
    def view_thread(request: Request, page_id: str, thread_id: str):
        return render_thread(request, *load_thread(page_id, thread_id))

    if channel.prompt:
        @channel_routes.post("/view/{page_id}/{thread_id}/preview")
        def preview_thread(request: Request, page_id: str, thread_id: str):
            current, error, status_code = load_thread(page_id, thread_id)
            draft = None
            if current:
                history = to_history(current)
                if not history:
                    error, status_code = "There is no text to reply to.", 400
                else:
                    reply = generate_reply(history, system_prompt_for(channel, current))
                    if reply:
                        draft = reply[: channel.max_text_length]
                    else:
                        error, status_code = "The agent could not generate a reply.", 502
            return render_thread(request, current, error, status_code, draft)

        @channel_routes.post("/view/{page_id}/{thread_id}/send")
        def send_thread_reply(
            request: Request,
            page_id: str,
            thread_id: str,
            body: bytes = Body(),
        ):
            current, error, status_code = load_thread(page_id, thread_id)
            text = parse_qs(body.decode()).get("text", [""])[0]
            text = text.replace("\r\n", "\n").strip()
            if current:
                if not text:
                    error, status_code = "There is no reply to send.", 400
                else:
                    try:
                        channel.send(current, text[: channel.max_text_length])
                    except GraphError as failure:
                        error, status_code = _permission_message(failure), 502
                    else:
                        return RedirectResponse(
                            f"/{channel.name}/view/{page_id}/{thread_id}", 303
                        )
            return render_thread(request, current, error, status_code, text or None)

    return channel_routes


for channel in CHANNELS:
    router.include_router(channel_router(channel))


@router.get("/events")
def show_events():
    return PlainTextResponse(read_events() or "No events yet.")


@router.get("/events/view")
def view_events(request: Request):
    return templates.TemplateResponse(
        request, "events.html", {"events": list_events(), "page_names": page_names()}
    )


@router.get("/connections")
def show_connections():
    return get_connections()


@router.get("/connections/view")
def view_connections(request: Request):
    return templates.TemplateResponse(
        request, "connections.html", {"connections": get_connections()}
    )


@router.get("/health")
def health():
    return {"status": "ok"}
