"""Trace IDs: one ID per request, carried through every stage and returned to the caller.

The ID lives in a context variable, so any code running for this request (the AI
pipeline, the database layer, the logger) can read it without passing it around.
"""

import re
import time
import uuid
from contextvars import ContextVar

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.logging import get_logger

TRACE_HEADER = "X-Trace-Id"
_VALID_TRACE_ID = re.compile(r"^[0-9a-f]{32}$")  # same format as OpenTelemetry trace IDs

trace_id_var: ContextVar[str | None] = ContextVar("trace_id", default=None)
# The caller's IP address, for the security event log (sign-ins, resets, lockouts).
client_ip_var: ContextVar[str | None] = ContextVar("client_ip", default=None)
logger = get_logger("vaultify.http")


def new_trace_id() -> str:
    return uuid.uuid4().hex


def get_trace_id() -> str | None:
    """The current request's trace ID (None outside a request)."""
    return trace_id_var.get()


class TraceIdMiddleware(BaseHTTPMiddleware):
    """Give every request a trace ID, time it, log it, and return the ID in a header."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Reuse an incoming ID only if it is well-formed; never trust arbitrary input.
        incoming = request.headers.get(TRACE_HEADER, "").lower()
        trace_id = incoming if _VALID_TRACE_ID.match(incoming) else new_trace_id()
        token = trace_id_var.set(trace_id)
        ip_token = client_ip_var.set(request.client.host if request.client else None)
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception as error:  # any unexpected crash
            duration_ms = round((time.perf_counter() - started) * 1000)
            # Log only the error *type*: messages can contain customer text.
            logger.error(
                "request failed",
                extra={
                    "event": "http_request",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": 500,
                    "duration_ms": duration_ms,
                    "error_category": type(error).__name__,
                },
            )
            response = JSONResponse(
                status_code=500,
                content={
                    "detail": "Something went wrong. Quote this trace ID to support.",
                    "trace_id": trace_id,
                },
            )
        else:
            duration_ms = round((time.perf_counter() - started) * 1000)
            logger.info(
                "request completed",
                extra={
                    "event": "http_request",
                    "method": request.method,
                    "path": request.url.path,  # path only: query strings may hold emails
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
        finally:
            trace_id_var.reset(token)
            client_ip_var.reset(ip_token)

        response.headers[TRACE_HEADER] = trace_id
        return response
