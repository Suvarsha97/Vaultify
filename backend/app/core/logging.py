"""Structured JSON logs: one JSON object per line, always with the trace ID.

Only fields on the SAFE_FIELDS list are written. Anything else passed to the logger is
dropped, so customer text or secrets cannot leak into the logs by accident.
"""

import json
import logging
import sys
from datetime import datetime, timezone

SAFE_FIELDS = (
    "event",
    "method",
    "path",
    "status_code",
    "stage",
    "status",
    "duration_ms",
    "error_category",
    "run_id",
    "run_type",
    "model_id",
    "ticket_id",
    "entity_counts",
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        from app.core.tracing import get_trace_id  # imported here to avoid a circular import

        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": getattr(record, "trace_id", None) or get_trace_id(),
        }
        for key in SAFE_FIELDS:
            if hasattr(record, key):
                entry[key] = getattr(record, key)
        return json.dumps(entry, default=str)


def setup_logging(level: str = "INFO") -> None:
    """Send all logs to the console as JSON lines."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    # Our middleware already logs every request, so silence uvicorn's duplicate access log.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
