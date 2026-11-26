"""The demo kit: one entry point, read-only checks, and the right accounts."""

import pytest

from app import demo


def test_accounts_lists_the_staff_and_customer_sign_ins(capsys):
    assert demo.main(["accounts"]) == 0
    out = capsys.readouterr().out
    assert "suvarsha.vaultify@gmail.com" in out and "/staff/signin" in out
    assert "priya.menon.demo@gmail.com" in out and demo.DEMO_PASSWORD in out


def test_status_reports_readiness_without_changing_anything(db_session, capsys):
    assert demo.main(["status"]) in (0, 1)  # 1 = something to do before the demo
    out = capsys.readouterr().out
    assert "Vaultify demo readiness" in out and "Schema" in out and "Incidents" in out


def test_unknown_commands_are_refused():
    with pytest.raises(SystemExit):
        demo.main(["reset"])  # deleting data is never part of the demo kit
