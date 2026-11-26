"""Report numbers come from the project itself, not from memory."""

from app.db.base import Base
from app.eval import report_numbers


def test_product_numbers_are_counted_from_the_code():
    text = "\n".join(report_numbers.code_numbers())
    assert f"| Database tables | {len(Base.metadata.tables)} |" in text
    assert "| Policy pages (the AI's only source of facts) | 24 |" in text
    assert "| API endpoints | 0 |" not in text  # endpoints are really counted


def test_evaluation_numbers_come_from_the_saved_reports():
    text = "\n".join(report_numbers.evaluation_numbers())
    assert "Intent macro-F1" in text and "P1 recall" in text
    assert "gpt-4o" in text  # the newest gpt-4o report in docs/evaluation/
