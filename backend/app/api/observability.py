"""Observability for the AI: how many calls, how many failed, how fast, how useful.

Everything here is computed from the ai_runs, trace_events and ai_feedback tables,
so the dashboard numbers can always be checked with plain SQL.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import case, func, select

from app.api.deps import AgentUser, DbSession
from app.core.config import get_settings
from app.db.enums import EditLevel, RunStatus, RunType
from app.db.models import AiFeedback, AiRun
from app.schemas.agent import RunOut, RunWithTrace
from app.schemas.observability import (
    Alert,
    AlertStatus,
    FeedbackDay,
    FeedbackStats,
    GroupStats,
    ObservabilitySummary,
    TimeBucket,
)

router = APIRouter(prefix="/observability", tags=["observability"])

RECENT_RUNS = 10  # the alert looks at the last 10 AI calls ...
FAILURE_ALERT_AT = 3  # ... and fires when 3 or more of them failed

Hours = Annotated[int, Query(ge=1, le=24 * 90)]
FAILED = case((AiRun.status == RunStatus.FAILED, 1), else_=0)
HELPFUL = case((AiFeedback.helpful.is_(True), 1.0), else_=0.0)


def _percentile(fraction: float):
    return func.percentile_cont(fraction).within_group(AiRun.latency_ms)


def _since(hours: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=hours)


def _rounded(value) -> float | None:
    return round(float(value), 1) if value is not None else None


@router.get("/summary", response_model=ObservabilitySummary)
def summary(user: AgentUser, db: DbSession, hours: Hours = 168) -> ObservabilitySummary:
    """Headline numbers for the dashboard (default: the last 7 days)."""
    since = _since(hours)
    slow_ms = get_settings().slow_call_ms
    in_window = AiRun.created_at >= since

    totals = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(FAILED), 0),
            _percentile(0.50),
            _percentile(0.95),
            func.coalesce(func.sum(case((AiRun.latency_ms > slow_ms, 1), else_=0)), 0),
        ).where(in_window)
    ).one()
    runs, failed, p50, p95, slow = totals

    errors = db.execute(
        select(AiRun.error_type, func.count())
        .where(in_window, AiRun.error_type.is_not(None))
        .group_by(AiRun.error_type)
    )
    groups = db.execute(
        select(AiRun.model_id, AiRun.run_type, func.count(), func.sum(FAILED), _percentile(0.95))
        .where(in_window)
        .group_by(AiRun.model_id, AiRun.run_type)
        .order_by(AiRun.model_id, AiRun.run_type)
    )

    return ObservabilitySummary(
        window_hours=hours,
        since=since,
        runs=runs,
        succeeded=runs - failed,
        failed=failed,
        error_rate=round(failed / runs, 3) if runs else 0.0,
        p50_ms=_rounded(p50),
        p95_ms=_rounded(p95),
        slow_calls=slow,
        slow_call_threshold_ms=slow_ms,
        errors_by_type={error.value: count for error, count in errors},
        by_model_and_run_type=[
            GroupStats(
                model_id=model,
                run_type=run_type,
                runs=count,
                failed=fails,
                error_rate=round(fails / count, 3),
                p95_ms=_rounded(p95_group),
            )
            for model, run_type, count, fails, p95_group in groups
        ],
        feedback=_feedback_stats(db, since),
    )


def _feedback_stats(db, since: datetime) -> FeedbackStats:
    rows = db.execute(
        select(AiFeedback.edit_level, func.count(), func.sum(HELPFUL))
        .where(AiFeedback.reviewed_at >= since)
        .group_by(AiFeedback.edit_level)
    ).all()
    levels = {level.value: 0 for level in EditLevel}
    helpful = 0.0
    for level, count, helpful_count in rows:
        levels[level.value] = count
        helpful += helpful_count or 0
    total = sum(levels.values())
    light = levels[EditLevel.NONE.value] + levels[EditLevel.MINOR.value]
    return FeedbackStats(
        total=total,
        helpful_rate=round(helpful / total, 3) if total else None,
        edit_levels=levels,
        no_or_minor_edit_rate=round(light / total, 3) if total else None,
    )


@router.get("/timeseries", response_model=list[TimeBucket])
def timeseries(
    user: AgentUser,
    db: DbSession,
    hours: Hours = 24,
    bucket: Annotated[str, Query(pattern="^(hour|day)$")] = "hour",
) -> list[TimeBucket]:
    """Runs, failures and p95 latency per hour (or day), for the dashboard chart."""
    start = func.date_trunc(bucket, AiRun.created_at)
    rows = db.execute(
        select(start, func.count(), func.sum(FAILED), _percentile(0.95))
        .where(AiRun.created_at >= _since(hours))
        .group_by(start)
        .order_by(start)
    )
    return [
        TimeBucket(bucket_start=b, runs=count, failed=fails, p95_ms=_rounded(p95))
        for b, count, fails, p95 in rows
    ]


@router.get("/feedback-trend", response_model=list[FeedbackDay])
def feedback_trend(
    user: AgentUser, db: DbSession, days: Annotated[int, Query(ge=1, le=90)] = 14
) -> list[FeedbackDay]:
    """How useful agents found the AI, day by day."""
    day = func.date_trunc("day", AiFeedback.reviewed_at)
    rows = db.execute(
        select(
            day,
            func.count(),
            func.avg(HELPFUL),
            func.sum(case((AiFeedback.edit_level == EditLevel.MAJOR, 1), else_=0)),
        )
        .where(AiFeedback.reviewed_at >= _since(days * 24))
        .group_by(day)
        .order_by(day)
    )
    return [
        FeedbackDay(day=d, ratings=count, helpful_rate=round(float(rate), 3), major_edits=major)
        for d, count, rate, major in rows
    ]


@router.get("/alerts", response_model=AlertStatus)
def alerts(user: AgentUser, db: DbSession) -> AlertStatus:
    """Alert when 3 of the last 10 AI calls failed, or when any of them was too slow."""
    slow_ms = get_settings().slow_call_ms
    recent = list(db.scalars(select(AiRun).order_by(AiRun.created_at.desc()).limit(RECENT_RUNS)))
    found = []

    failed = [run for run in recent if run.status == RunStatus.FAILED]
    if len(failed) >= FAILURE_ALERT_AT:
        found.append(
            Alert(
                code="failure_burst",
                severity="critical",
                message=f"{len(failed)} of the last {len(recent)} AI calls failed",
                run_ids=[str(run.run_id) for run in failed],
            )
        )

    slow = [run for run in recent if run.latency_ms > slow_ms]
    if slow:
        slowest = max(run.latency_ms for run in slow)
        found.append(
            Alert(
                code="slow_calls",
                severity="warning",
                message=(
                    f"{len(slow)} of the last {len(recent)} AI calls took longer than "
                    f"{slow_ms} ms (slowest: {slowest} ms)"
                ),
                run_ids=[str(run.run_id) for run in slow],
            )
        )
    return AlertStatus(checked_runs=len(recent), alerts=found)


# ---------------------------------------------------------------------------
# Trace explorer
# ---------------------------------------------------------------------------
@router.get("/runs", response_model=list[RunOut])
def list_runs(
    user: AgentUser,
    db: DbSession,
    trace_id: Annotated[str | None, Query(max_length=32)] = None,
    ticket_id: Annotated[str | None, Query(max_length=20)] = None,
    run_status: RunStatus | None = None,
    run_type: RunType | None = None,
    slow_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AiRun]:
    """Find AI runs: by trace ID (from an X-Trace-Id header), ticket, status, type or speed."""
    query = select(AiRun).order_by(AiRun.created_at.desc()).limit(limit)
    if trace_id:
        query = query.where(AiRun.trace_id == trace_id.lower())
    if ticket_id:
        query = query.where(AiRun.ticket_id == ticket_id)
    if run_status:
        query = query.where(AiRun.status == run_status)
    if run_type:
        query = query.where(AiRun.run_type == run_type)
    if slow_only:
        query = query.where(AiRun.latency_ms > get_settings().slow_call_ms)
    return list(db.scalars(query))


@router.get("/runs/{run_id}", response_model=RunWithTrace)
def run_detail(run_id: uuid.UUID, user: AgentUser, db: DbSession) -> AiRun:
    """One run with every timed stage: where the time went, and where it failed."""
    run = db.get(AiRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return run
