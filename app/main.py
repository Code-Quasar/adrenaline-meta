from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.config import settings

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_id": settings.meta_app_id,
            "api_version": settings.meta_graph_api_version,
            "config_id": settings.meta_login_config_id,
        },
    )


class AuthCallback(BaseModel):
    access_token: str


@app.post("/auth/callback", status_code=204)
def auth_callback(payload: AuthCallback):
    # Temporary, for local development: remove once the token is stored server-side.
    print(f"Access token: {payload.access_token}", flush=True)


@app.get("/health")
def health():
    return {"status": "ok"}
