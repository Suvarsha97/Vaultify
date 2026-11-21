"""Observability endpoints. Needs PostgreSQL; everything is rolled back afterwards."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.ai.fake_provider import FakeProvider
from app.db.enums import ErrorCategory, RunStatus, RunType
from app.db.models import AiRun
from app.schemas.ticket import TicketCreate
from app.services.ticket_pipeline import create_ticket
from tests.conftest import login


@pytest.fixture
def agent_headers(client, agent):
    return login(client, "/auth/agent/login", agent.email)


def _add_recent_runs(db_session, latencies, failed_positions=()):
    """Add runs dated in the future, so they are guaranteed to be 'the last 10'."""
    start = datetime.now(timezone.utc) + timedelta(hours=1)
    for position, latency in enumerate(latencies):
        failed = position in failed_positions
        db_session.add(
            AiRun(
                trace_id=uuid.uuid4().hex,
                run_type=RunType.CHAT,
                model_id="test-model",
                prompt_version="test",
                status=RunStatus.FAILED if failed else RunStatus.SUCCESS,
                latency_ms=latency,
                error_type=ErrorCategory.TIMEOUT if failed else None,
                created_at=start + timedelta(seconds=position),
            )
        )
    db_session.flush()


def test_customers_cannot_see_observability(client, customer):
    headers = login(client, "/auth/login", customer.email)
    assert client.get("/observability/summary", headers=headers).status_code == 403


def test_dashboard_totals_match_plain_sql(client, agent_headers, db_session, customer):
    """v5 check: the dashboard numbers must equal a direct SQL query on ai_runs."""
    create_ticket(
        db_session,
        customer,
        TicketCreate(
            product="payments", subject="ATM", description="No cash came out of the ATM today."
        ),
        FakeProvider(),
    )
    create_ticket(
        db_session,
        customer,
        TicketCreate(
            product="payments", subject="Pending", description="My transfer is pending since today."
        ),
        FakeProvider(mode="timeout"),
    )

    api = client.get("/observability/summary", params={"hours": 24}, headers=agent_headers).json()
    runs, failed, p95 = db_session.execute(
        text(
            "SELECT count(*), count(*) FILTER (WHERE status = 'failed'), "
            "percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) "
            "FROM ai_runs WHERE created_at >= now() - interval '24 hours'"
        )
    ).one()
    assert api["runs"] == runs
    assert api["failed"] == failed
    assert api["p95_ms"] == round(float(p95), 1)
    assert api["errors_by_type"].get("timeout", 0) >= 1
    assert sum(group["runs"] for group in api["by_model_and_run_type"]) == runs


def test_failure_burst_alert(client, agent_headers, db_session):
    _add_recent_runs(db_session, [500] * 10, failed_positions={2, 5, 9})
    alerts = client.get("/observability/alerts", headers=agent_headers).json()["alerts"]
    assert [alert["code"] for alert in alerts] == ["failure_burst"]
    assert "3 of the last 10" in alerts[0]["message"]
    assert len(alerts[0]["run_ids"]) == 3


def test_slow_call_alert(client, agent_headers, db_session):
    _add_recent_runs(db_session, [500] * 9 + [9500])
    alerts = client.get("/observability/alerts", headers=agent_headers).json()["alerts"]
    assert [alert["code"] for alert in alerts] == ["slow_calls"]
    assert "9500 ms" in alerts[0]["message"]


def test_no_alerts_when_recent_runs_are_healthy(client, agent_headers, db_session):
    _add_recent_runs(db_session, [500] * 8, failed_positions={1, 4})  # 2 failures: below 3
    _add_recent_runs(db_session, [600, 700])
    assert client.get("/observability/alerts", headers=agent_headers).json()["alerts"] == []


def test_trace_explorer_finds_a_run_by_trace_id(client, agent_headers, db_session, customer):
    ticket = create_ticket(
        db_session,
        customer,
        TicketCreate(
            product="cards", subject="Card", description="My card is not working at shops."
        ),
        FakeProvider(),
    )
    run = ticket.ai_runs[-1]

    found = client.get(
        "/observability/runs", params={"trace_id": run.trace_id}, headers=agent_headers
    ).json()
    assert [r["run_id"] for r in found] == [str(run.run_id)]
    assert found[0]["ticket_id"] == ticket.ticket_id

    detail = client.get(f"/observability/runs/{run.run_id}", headers=agent_headers).json()
    assert detail["trace_events"][0]["span_name"] == "input_validation"
    assert (
        client.get(f"/observability/runs/{uuid.uuid4()}", headers=agent_headers).status_code == 404
    )


def test_charts_respond(client, agent_headers, db_session):
    _add_recent_runs(db_session, [500, 600])
    series = client.get(
        "/observability/timeseries", params={"hours": 48}, headers=agent_headers
    ).json()
    assert all({"bucket_start", "runs", "failed", "p95_ms"} <= set(b) for b in series)
    trend = client.get("/observability/feedback-trend", headers=agent_headers)
    assert trend.status_code == 200
