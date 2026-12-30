import hashlib
import hmac
import json
import secrets

from fastapi import APIRouter, BackgroundTasks, Query, Request
from fastapi.responses import PlainTextResponse

from app.channels import CHANNELS
from app.core.config import settings
from app.core.events import save_event

router = APIRouter()


@router.get("/webhook")
def verify_webhook(
    mode: str = Query("", alias="hub.mode"),
    verify_token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
):
    token_matches = secrets.compare_digest(
        verify_token.encode(), settings.meta_verify_token.encode()
    )
    if mode != "subscribe" or not token_matches:
        return PlainTextResponse("Verification failed.", 403)
    return PlainTextResponse(challenge)


@router.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    body = await request.body()
    # Meta signs the raw body with the app secret.
    expected = "sha256=" + hmac.new(
        settings.meta_app_secret.encode(), body, hashlib.sha256
    ).hexdigest()
    signature = request.headers.get("X-Hub-Signature-256", "")
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        return PlainTextResponse("Invalid signature.", 403)
    event = json.loads(body)
    save_event(event)
    # Process after responding: Meta expects a fast 200.
    for channel in CHANNELS:
        for job in channel.event_jobs(event):
            background_tasks.add_task(job)
    return PlainTextResponse("EVENT_RECEIVED")
