import json
import logging
import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter
from app.core.tracing import TRACE_HEADER, TraceIdMiddleware, trace_id_var
from app.main import app

client = TestClient(app)
HEX32 = re.compile(r"^[0-9a-f]{32}$")


def test_every_response_has_a_trace_id():
    response = client.get("/health")
    assert HEX32.match(response.headers[TRACE_HEADER])


def test_each_request_gets_a_different_trace_id():
    first = client.get("/health").headers[TRACE_HEADER]
    second = client.get("/health").headers[TRACE_HEADER]
    assert first != second


def test_valid_incoming_trace_id_is_reused():
    trace_id = "0123456789abcdef0123456789abcdef"
    response = client.get("/health", headers={TRACE_HEADER: trace_id})
    assert response.headers[TRACE_HEADER] == trace_id


def test_malformed_incoming_trace_id_is_replaced():
    response = client.get("/health", headers={TRACE_HEADER: "<script>alert(1)</script>"})
    assert HEX32.match(response.headers[TRACE_HEADER])


def test_crash_returns_500_with_trace_id_and_no_details():
    broken = FastAPI()
    broken.add_middleware(TraceIdMiddleware)

    @broken.get("/boom")
    def boom():
        raise RuntimeError("customer OTP 482913 leaked into an error message")

    response = TestClient(broken, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json()["trace_id"] == response.headers[TRACE_HEADER]
    assert "482913" not in response.text


def test_json_log_has_trace_id_and_drops_unsafe_fields():
    token = trace_id_var.set("f" * 32)
    try:
        record = logging.LogRecord("vaultify", logging.INFO, __file__, 1, "stage done", None, None)
        record.stage = "pii_redaction"
        record.duration_ms = 12
        record.description = "My OTP is 482913"  # not a safe field: must be dropped
        line = json.loads(JsonFormatter().format(record))
    finally:
        trace_id_var.reset(token)

    assert line["trace_id"] == "f" * 32
    assert line["stage"] == "pii_redaction"
    assert line["duration_ms"] == 12
    assert "description" not in line
