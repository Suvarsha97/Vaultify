"""Response shapes for the observability dashboard and trace explorer."""

from datetime import datetime

from pydantic import BaseModel

from app.db.enums import RunType


class GroupStats(BaseModel):
    """One row of 'error rate and p95 latency by model and run type'."""

    model_id: str
    run_type: RunType
    runs: int
    failed: int
    error_rate: float  # 0 to 1
    p95_ms: float | None


class FeedbackStats(BaseModel):
    total: int
    helpful_rate: float | None  # share of ratings marked helpful
    edit_levels: dict[str, int]  # none / minor / major
    no_or_minor_edit_rate: float | None  # v5 target: at least 0.60


class ObservabilitySummary(BaseModel):
    window_hours: int
    since: datetime
    runs: int
    succeeded: int
    failed: int
    error_rate: float
    p50_ms: float | None
    p95_ms: float | None
    slow_calls: int  # slower than SLOW_CALL_MS
    slow_call_threshold_ms: int
    errors_by_type: dict[str, int]
    by_model_and_run_type: list[GroupStats]
    feedback: FeedbackStats


class TimeBucket(BaseModel):
    bucket_start: datetime
    runs: int
    failed: int
    p95_ms: float | None


class FeedbackDay(BaseModel):
    day: datetime
    ratings: int
    helpful_rate: float
    major_edits: int


class Alert(BaseModel):
    code: str  # failure_burst or slow_calls
    severity: str  # critical or warning
    message: str
    run_ids: list[str]


class AlertStatus(BaseModel):
    checked_runs: int  # how many recent runs were looked at
    alerts: list[Alert]
