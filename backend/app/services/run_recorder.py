"""Record one AI run: time each stage (span), log it, and save it as ai_runs + trace_events.

recorder = RunRecorder(RunType.TRIAGE, model_id="gpt-4o", prompt_version="triage-v1")
with recorder.span("pii_redaction"):
    ...
run = recorder.build_run(ticket_id=..., status=RunStatus.SUCCESS)
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from app.ai.provider import AIError
from app.core.logging import get_logger
from app.core.tracing import get_trace_id, new_trace_id
from app.db.enums import ErrorCategory, RunStatus, RunType, SpanStatus
from app.db.models import AiRun, TraceEvent

logger = get_logger("vaultify.ai")


@dataclass
class SpanRecord:
    name: str
    started_at: datetime
    duration_ms: int
    status: SpanStatus
    error_category: ErrorCategory | None = None


class RunRecorder:
    def __init__(self, run_type: RunType, model_id: str, prompt_version: str):
        self.run_type = run_type
        self.model_id = model_id
        self.prompt_version = prompt_version
        self.trace_id = get_trace_id() or new_trace_id()  # same ID as the HTTP request
        self.spans: list[SpanRecord] = []
        self.tokens_in = 0
        self.tokens_out = 0
        self._started = time.perf_counter()

    @contextmanager
    def span(self, name: str) -> Iterator[None]:
        """Time one stage. An exception inside is recorded, then re-raised."""
        started_at = datetime.now(timezone.utc)
        start = time.perf_counter()
        status, category = SpanStatus.OK, None
        try:
            yield
        except AIError as error:
            status, category = SpanStatus.ERROR, error.category
            raise
        except Exception:
            status, category = SpanStatus.ERROR, ErrorCategory.UNKNOWN
            raise
        finally:
            duration = max(1, round((time.perf_counter() - start) * 1000))
            self.spans.append(SpanRecord(name, started_at, duration, status, category))
            logger.info(
                "stage done",
                extra={
                    "event": "ai_stage",
                    "run_type": self.run_type.value,
                    "stage": name,
                    "status": status.value,
                    "duration_ms": duration,
                    "error_category": category.value if category else None,
                },
            )

    def add_tokens(self, tokens_in: int | None, tokens_out: int | None) -> None:
        self.tokens_in += tokens_in or 0
        self.tokens_out += tokens_out or 0

    @property
    def elapsed_ms(self) -> int:
        return max(1, round((time.perf_counter() - self._started) * 1000))

    def build_run(
        self,
        *,
        ticket_id: str | None,
        status: RunStatus,
        error_type: ErrorCategory | None = None,
    ) -> AiRun:
        """Create the ai_runs row and its trace_events rows (the caller adds them to the DB)."""
        run = AiRun(
            ticket_id=ticket_id,
            trace_id=self.trace_id,
            run_type=self.run_type,
            model_id=self.model_id,
            prompt_version=self.prompt_version,
            status=status,
            latency_ms=self.elapsed_ms,
            tokens_in=self.tokens_in or None,
            tokens_out=self.tokens_out or None,
            error_type=error_type,
            # Python's clock, not the database's: several runs can share one transaction.
            created_at=datetime.now(timezone.utc),
        )
        run.trace_events = [
            TraceEvent(
                trace_id=self.trace_id,
                span_name=span.name,
                started_at=span.started_at,
                duration_ms=span.duration_ms,
                status=span.status,
                error_category=span.error_category,
            )
            for span in self.spans
        ]
        logger.info(
            "ai run finished",
            extra={
                "event": "ai_run",
                "run_type": self.run_type.value,
                "model_id": self.model_id,
                "status": status.value,
                "duration_ms": run.latency_ms,
                "error_category": error_type.value if error_type else None,
                "ticket_id": ticket_id,
            },
        )
        return run
