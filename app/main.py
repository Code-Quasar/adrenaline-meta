from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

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


@app.get("/health")
def health():
    return {"status": "ok"}
