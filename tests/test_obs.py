import time

from fastapi.testclient import TestClient

from obs.analytics import evaluate_alerts, percentile, summarize
from obs.api import app
from obs.redact import luhn_ok, redact


def test_redacts_email_phone_ssn_and_valid_card_only():
    text = "mail jo@example.com, call 555-123-4567, ssn 123-45-6789, card 4111 1111 1111 1111, order 1234 5678"
    out, counts = redact(text)
    assert "jo@example.com" not in out and "[EMAIL]" in out
    assert "[SSN]" in out and "[CARD]" in out
    assert "1234 5678" in out  # not a Luhn-valid card, so kept
    assert counts["CARD"] == 1


def test_luhn():
    assert luhn_ok("4111111111111111")
    assert not luhn_ok("4111111111111112")


def test_percentile_nearest_rank():
    vals = [10, 20, 30, 40, 50]
    assert percentile(vals, 50) == 30
    assert percentile(vals, 95) == 50
    assert percentile([], 95) == 0.0


def test_summary_counts_errors_and_tokens():
    rows = [
        {"model": "m", "latency_ms": 100, "status": "ok", "input_tokens": 10, "output_tokens": 5},
        {"model": "m", "latency_ms": 900, "status": "error", "input_tokens": 20, "output_tokens": 0},
    ]
    s = summarize(rows)["m"]
    assert s["calls"] == 2 and s["error_rate"] == 0.5 and s["input_tokens"] == 30


def test_alerts_fire_on_errors_latency_and_prompt_drift():
    current = {"m": {"calls": 50, "error_rate": 0.2, "p95_ms": 3000.0, "mean_prompt_tokens": 500.0}}
    rules = {a.rule for a in evaluate_alerts(current, {"m": 100.0})}
    assert rules == {"error_rate", "latency_p95", "prompt_drift"}


def test_quiet_when_healthy():
    current = {"m": {"calls": 50, "error_rate": 0.01, "p95_ms": 300.0, "mean_prompt_tokens": 100.0}}
    assert evaluate_alerts(current, {"m": 100.0}) == []


def test_api_ingest_redacts_before_storage_and_reports_it():
    client = TestClient(app)
    h = {"x-api-key": "ingest-acme"}
    body = {"spans": [{"trace_id": "t1", "span_id": "s1", "model": "m1", "latency_ms": 120,
                       "input_tokens": 40, "output_tokens": 10, "status": "ok",
                       "prompt": "email me at pat@corp.io", "output": "done"}]}
    r = client.post("/v1/spans", json=body, headers=h)
    assert r.status_code == 202
    assert r.json()["pii_redacted"] == {"EMAIL": 1}
    stats = client.get("/v1/stats", headers=h).json()
    assert stats["m1"]["calls"] == 1
    from obs.api import store
    stored = store.query("acme", time.time() - 60)
    assert all("pat@corp.io" not in row["prompt"] for row in stored)


def test_api_requires_key():
    assert TestClient(app).get("/v1/stats").status_code == 401
