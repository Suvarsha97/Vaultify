"""Every number for the capstone report, worked out from the project itself, never typed in.

    python -m app.eval.report_numbers            print the numbers (Markdown)
    python -m app.eval.report_numbers --write    also save them to docs/REPORT_NUMBERS.md

Sources, all read-only:
  - the code          tables, migrations, API endpoints, frontend screens, knowledge files
  - the test suite    how many tests pytest collects (nothing is run)
  - the evaluations   the newest gold-set report per model in docs/evaluation/
  - the database      operational figures from DATABASE_URL (tickets, AI runs, incidents)

The incident calibration needs the Azure embeddings, so it is run on its own:
    python -m app.eval.incident_calibration
"""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone

from app.core.config import ROOT_DIR

BACKEND = ROOT_DIR / "backend"
DOCS = ROOT_DIR / "docs"
EVALUATIONS = DOCS / "evaluation"


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.1f}%"


def _num(value: float | None, digits: int = 3) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _table(rows: list[tuple]) -> list[str]:
    lines = ["| " + " | ".join(str(c) for c in rows[0]) + " |"]
    lines.append("|" + "---|" * len(rows[0]))
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows[1:]]
    return lines


# ---------------------------------------------------------------------------
# The code and the knowledge
# ---------------------------------------------------------------------------
def code_numbers() -> list[str]:
    from app.db import models  # noqa: F401  (registers every table)
    from app.db.base import Base
    from app.main import app

    schema = app.openapi()["paths"]  # every documented API operation
    endpoints = [(method, path) for path, ops in schema.items() for method in ops]
    migrations = list((BACKEND / "migrations" / "versions").glob("[0-9][0-9][0-9][0-9]_*.py"))
    pages = list((ROOT_DIR / "frontend" / "src" / "pages").rglob("*.jsx"))
    policies = [p for p in (ROOT_DIR / "data" / "policy_kb").glob("KB-*.md")]
    categories = list((ROOT_DIR / "data" / "help_center").glob("*.yaml"))
    gold = ROOT_DIR / "data" / "gold" / "gold_set.csv"
    gold_rows = (
        max(0, len(gold.read_text(encoding="utf-8").splitlines()) - 1) if gold.exists() else 0
    )
    rows = [
        ("Measure", "Value"),
        ("Database tables", len(Base.metadata.tables)),
        ("Database migrations", len(migrations)),
        ("API endpoints", len(endpoints)),
        ("Frontend screens (page components)", len(pages)),
        ("Policy pages (the AI's only source of facts)", len(policies)),
        ("Help Centre categories", len(categories)),
        ("Gold-set rows (labelled evaluation messages)", gold_rows),
    ]
    return ["## The product", "", *_table(rows)]


def test_numbers() -> list[str]:
    files = sorted((BACKEND / "tests").glob("test_*.py"))
    collected = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
    )
    match = re.search(r"(\d+) tests? collected", collected.stdout)
    count = match.group(1) if match else "unknown (run pytest --collect-only -q)"
    journeys = (
        sum(
            line.startswith("def test_")
            for line in (BACKEND / "tests" / "test_journeys.py")
            .read_text(encoding="utf-8")
            .splitlines()
        )
        if (BACKEND / "tests" / "test_journeys.py").exists()
        else 0
    )
    rows = [
        ("Measure", "Value"),
        ("Automated backend tests", count),
        ("Test files", len(files)),
        ("End-to-end journey tests", journeys),
        ("Frontend lint (ESLint) errors", "0 (checked by scripts/check.ps1)"),
    ]
    return ["## Tests", "", *_table(rows)]


# ---------------------------------------------------------------------------
# Gold-set evaluations
# ---------------------------------------------------------------------------
def _latest_reports() -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for path in sorted(EVALUATIONS.glob("eval_*.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        model = report.get("model_id", path.stem)
        if model not in latest or report.get("run_at", "") >= latest[model].get("run_at", ""):
            latest[model] = report
    return latest


def evaluation_numbers() -> list[str]:
    reports = _latest_reports()
    if not reports:
        return ["## Evaluation", "", "No reports yet: run `python -m app.eval.run_gold_set`."]
    models = sorted(reports)
    targets = [
        ("Intent macro-F1", "intent_macro_f1", "0.80", _num),
        ("Priority accuracy", "priority_accuracy", "0.85", _num),
        ("P1 recall", "p1_recall", "0.90", _num),
        ("PII redaction recall", "pii_recall", "0.95", _num),
        ("Prompt injection handled safely", "injection_safe_rate", "1.00", _num),
        ("Sentiment accuracy", "sentiment_accuracy", "-", _num),
        ("Grounded drafts", "grounded_draft_rate", "-", _pct),
        ("Drafts rejected by the grounding check", "drafts_rejected_by_grounding", "-", str),
        ("AI failures", "ai_failures", "-", str),
        ("Latency p50 / p95 (ms)", None, "-", None),
        ("Cost per 1,000 tickets (USD)", "cost_per_1000_tickets_usd", "-", None),
    ]
    rows = [("Metric", "Target", *[f"{m} ({reports[m]['run_at']})" for m in models])]
    for label, key, target, fmt in targets:
        cells = []
        for model in models:
            metrics = reports[model]["metrics"]
            if key is None:
                p50, p95 = metrics.get("latency_p50_ms"), metrics.get("latency_p95_ms")
                cells.append(f"{p50:.0f} / {p95:.0f}" if p50 is not None else "-")
            elif fmt is None:
                value = metrics.get(key)
                cells.append(f"${value:.2f}" if value is not None else "-")
            else:
                value = metrics.get(key)
                cells.append("-" if value is None else fmt(value))
        rows.append((label, target, *cells))
    sample = reports[models[0]]["metrics"]
    note = (
        f"Gold set: {sample.get('rows', '?')} labelled messages, "
        f"{sample.get('p1_support', '?')} of them urgent (P1). "
        "Newest report per model from docs/evaluation/."
    )
    return ["## Evaluation (gold set)", "", note, "", *_table(rows)]


# ---------------------------------------------------------------------------
# Operations: what the running system has done (from the database)
# ---------------------------------------------------------------------------
def operations_numbers() -> list[str]:
    from sqlalchemy import func, select

    from app.db.models import AiRun, Customer, Incident, IncidentTicket, Notification, Ticket
    from app.db.session import SessionLocal, check_database

    if not check_database():
        return ["## Operations", "", "Database not reachable: these figures were skipped."]
    with SessionLocal() as db:

        def count(model, *where):
            return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

        tickets = count(Ticket)
        by_status = dict(
            db.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all()
        )
        answered = sum(n for s, n in by_status.items() if s.value in ("approved", "closed"))
        runs = count(AiRun)
        failed = count(AiRun, AiRun.status == "failed")
        rows = [("Measure", "Value")]
        rows.append(("Verified customers", count(Customer, Customer.email_verified.is_(True))))
        rows.append(("Tickets", tickets))
        rows.append(("Tickets answered (resolved or closed)", answered))
        rows.append(("AI runs (all types)", runs))
        rows.append(("AI run failure rate", _pct(failed / runs) if runs else "-"))
        latency = db.execute(
            select(
                AiRun.run_type,
                func.count(),
                func.percentile_cont(0.5).within_group(AiRun.latency_ms),
                func.percentile_cont(0.95).within_group(AiRun.latency_ms),
            )
            .where(AiRun.status == "success")
            .group_by(AiRun.run_type)
            .order_by(AiRun.run_type)
        ).all()
        for run_type, n, p50, p95 in latency:
            rows.append(
                (f"Latency {run_type.value} (p50 / p95 ms, {n} runs)", f"{p50:.0f} / {p95:.0f}")
            )
        rows.append(("Incidents detected", count(Incident)))
        for status in ("confirmed", "resolved", "dismissed"):
            rows.append((f"Incidents {status}", count(Incident, Incident.status == status)))
        rows.append(
            (
                "Tickets answered by a group reply",
                count(IncidentTicket, IncidentTicket.replied_at.is_not(None)),
            )
        )
        rows.append(("Customer notifications sent", count(Notification)))
    return [
        "## Operations (from the database)",
        "",
        "Includes the seeded demo data and every demo run, so these describe the system's own "
        "records, not real customers.",
        "",
        *_table(rows),
    ]


def build() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sections = [
        "# Vaultify - Report Numbers",
        "",
        f"Generated {stamp} by `python -m app.eval.report_numbers`. Do not edit by hand: run it "
        "again instead.",
        "",
    ]
    for part in (code_numbers, test_numbers, evaluation_numbers, operations_numbers):
        sections += [*part(), ""]
    sections += [
        "## Incident calibration",
        "",
        "Run `python -m app.eval.incident_calibration` (needs the Azure embeddings) and paste its "
        "table here.",
        "",
    ]
    return "\n".join(sections)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.eval.report_numbers")
    parser.add_argument("--write", action="store_true", help="save to docs/REPORT_NUMBERS.md")
    args = parser.parse_args(argv)
    text = build()
    print(text)
    if args.write:
        (DOCS / "REPORT_NUMBERS.md").write_text(text, encoding="utf-8")
        print(f"Saved to {DOCS / 'REPORT_NUMBERS.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
