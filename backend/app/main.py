"""Vaultify API entry point.

Run from the backend folder:
    uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agent, auth, chat, health, observability, tickets
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.tracing import TRACE_HEADER, TraceIdMiddleware

settings = get_settings()
setup_logging(settings.log_level)

app = FastAPI(
    title="Vaultify API",
    description="AI-powered banking support ticket triage",
    version=settings.app_version,
)

# Every request gets a trace ID.
app.add_middleware(TraceIdMiddleware)

# Only the React app may call this API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[TRACE_HEADER],
)

# Register API routers after creating the app.
app.include_router(auth.router)
app.include_router(tickets.router)
app.include_router(health.router)
app.include_router(observability.router)
app.include_router(chat.router)
app.include_router(agent.router)
