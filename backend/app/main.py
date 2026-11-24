"""Vaultify API entry point.

Run from the backend folder:
    uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.api import agent, auth, chat, health, help, observability, tickets
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.tracing import TRACE_HEADER, TraceIdMiddleware
from app.db import models  # noqa: F401  (registers every table)
from app.db.base import Base
from app.db.session import engine

settings = get_settings()
setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create any NEW tables (e.g. after an update). Existing tables and data are untouched."""
    try:
        Base.metadata.create_all(engine)
    except SQLAlchemyError:
        pass  # database not reachable yet: /health/ready reports it
    yield


app = FastAPI(
    title="Vaultify API",
    description="AI-powered banking support ticket triage",
    version=settings.app_version,
    lifespan=lifespan,
)

# Every request gets a trace ID (added first, so it wraps everything else).
app.add_middleware(TraceIdMiddleware)

# Only the React app may call this API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[TRACE_HEADER],  # lets React read the trace ID from responses
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(tickets.router)
app.include_router(agent.router)
app.include_router(observability.router)
app.include_router(chat.router)
app.include_router(help.router)
