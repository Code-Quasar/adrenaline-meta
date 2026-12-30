from fastapi import FastAPI

from app.auth import routes as auth_routes
from app.web.routes import router as web_router
from app.webhook import router as webhook_router

app = FastAPI()
app.include_router(auth_routes.router)
app.include_router(webhook_router)
app.include_router(web_router)
