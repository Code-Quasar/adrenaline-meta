from urllib.parse import parse_qs

from fastapi import Body, FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse

from app import webhook
from app.auth import routes as auth_routes
from app.conversations import GraphError, get_conversation, get_conversations
from app.core.connections import get_connections
from app.core.events import list_events, read_events, save_reply
from app.core.llm import generate_reply
from app.core.tokens import page_names
from app.messenger import MAX_TEXT_LENGTH, send_error
from app.web.templating import templates

app = FastAPI()
app.include_router(auth_routes.router)
app.include_router(webhook.router)


@app.get("/events")
def show_events():
    return PlainTextResponse(read_events() or "No events yet.")


@app.get("/events/view")
def view_events(request: Request):
    return templates.TemplateResponse(
        request, "events.html", {"events": list_events(), "page_names": page_names()}
    )


@app.get("/conversations")
def show_conversations():
    conversations, errors = get_conversations()
    return {"conversations": conversations, "errors": errors}


@app.get("/conversations/view")
def view_conversations(request: Request):
    conversations, errors = get_conversations()
    return templates.TemplateResponse(
        request,
        "conversations.html",
        {
            "conversations": conversations,
            "errors": errors,
            "page_names": page_names(),
        },
    )


def load_conversation(
    page_id: str, conversation_id: str
) -> tuple[dict | None, str | None, int]:
    """Return (conversation, error, status code)."""
    try:
        conversation = get_conversation(page_id, conversation_id)
    except GraphError as failure:
        return None, str(failure), 502
    if not conversation:
        return None, "Conversation not found.", 404
    return conversation, None, 200


def render_conversation(
    request: Request,
    conversation: dict | None,
    error: str | None,
    status_code: int,
    draft: str | None = None,
):
    return templates.TemplateResponse(
        request,
        "conversation.html",
        {
            "conversation": conversation,
            "error": error,
            "draft": draft,
            "page_names": page_names(),
        },
        status_code=status_code,
    )


@app.get("/conversations/view/{page_id}/{conversation_id}")
def view_conversation(request: Request, page_id: str, conversation_id: str):
    return render_conversation(request, *load_conversation(page_id, conversation_id))


@app.post("/conversations/view/{page_id}/{conversation_id}/preview")
def preview_reply(request: Request, page_id: str, conversation_id: str):
    """Show what the agent would answer, without sending it."""
    conversation, error, status_code = load_conversation(page_id, conversation_id)
    draft = None
    if conversation:
        history = [
            {
                "role": "assistant" if message["from_page"] else "user",
                "content": message["text"],
            }
            for message in conversation["messages"]
            if message["text"]
        ]
        reply = generate_reply(history) if history else None
        if reply:
            draft = reply[:MAX_TEXT_LENGTH]
        else:
            error, status_code = "The agent could not generate a reply.", 502
    return render_conversation(request, conversation, error, status_code, draft)


@app.post("/conversations/view/{page_id}/{conversation_id}/send")
def send_reply(
    request: Request, page_id: str, conversation_id: str, body: bytes = Body()
):
    """Send the previewed reply to the customer from the Page."""
    conversation, error, status_code = load_conversation(page_id, conversation_id)
    text = parse_qs(body.decode()).get("text", [""])[0]
    # Forms submit line breaks as CRLF.
    text = text.replace("\r\n", "\n").strip()
    if conversation:
        if text:
            error = send_error(page_id, conversation["user_id"], text)
        else:
            error = "There is no reply to send."
        if not error:
            save_reply(page_id, conversation["user_id"], text[:MAX_TEXT_LENGTH])
            # Redirect so that reloading the page does not send again.
            return RedirectResponse(
                request.url_for(
                    "view_conversation",
                    page_id=page_id,
                    conversation_id=conversation_id,
                ).path,
                303,
            )
        status_code = 502
    return render_conversation(request, conversation, error, status_code, text or None)


@app.get("/connections")
def show_connections():
    return get_connections()


@app.get("/connections/view")
def view_connections(request: Request):
    return templates.TemplateResponse(
        request, "connections.html", {"connections": get_connections()}
    )


@app.get("/health")
def health():
    return {"status": "ok"}
