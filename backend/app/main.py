"""Vaultify API entry point.

Run from the backend folder:
    uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    admin,
    agent,
    auth,
    chat,
    health,
    help,
    incident_groups,
    me,
    observability,
    tickets,
)
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.tracing import TRACE_HEADER, TraceIdMiddleware
from app.db.migrate import migrate
from app.db.session import SessionLocal
from app.services.profiles.catalog import ensure_catalog

settings = get_settings()
setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Apply any new database migrations. Existing tables and data are kept."""
    try:
        migrate()
        with SessionLocal() as db:  # the fixed card catalog (idempotent)
            ensure_catalog(db)
            db.commit()
    except Exception:  # database not reachable yet: /health/ready reports it
        pass
    yield


app = FastAPI(
    title="Vaultify API",
    description="AI-powered banking support ticket triage",
    version=settings.app_version,
    lifespan=lifespan,
    # The interactive API docs are for development; production does not advertise the API.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

# Every request gets a trace ID (added first, so it wraps everything else).
app.add_middleware(TraceIdMiddleware)

# Security headers on every response, including error responses.
app.add_middleware(SecurityHeadersMiddleware)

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
app.include_router(admin.router)
app.include_router(me.router)
app.include_router(incident_groups.router)
