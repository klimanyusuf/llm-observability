# llm-observability

Trace and metrics ingestion for LLM applications. It redacts PII before storage, computes latency percentiles, token usage and estimated cost per model, and raises alerts for error spikes, latency and prompt drift.

## Why it exists

LLM features fail in ways normal APIs do not: prompts grow silently, costs climb with no obvious cause, and personal data ends up in logs. Standard APM does not capture prompts or token counts, and logging raw prompts is a privacy incident waiting to happen.

## What it does

- **Ingest** span batches (`POST /v1/spans`). Prompts and outputs are redacted on the way in. Raw text is never stored.
- **Redact** emails, US SSNs, phone numbers and card numbers. Card candidates must pass a Luhn check, which avoids masking order numbers.
- **Stats** per model: calls, error rate, p50 and p95 latency (nearest-rank), tokens and estimated cost.
- **Alerts:** error rate over 5 percent with at least 20 calls; p95 over 2 seconds; mean prompt size more than 1.5x its baseline.

## Run

```bash
pip install -r requirements.txt
pytest -q
uvicorn obs.api:app --reload
```

## Design decisions

- **Redact at ingest, not at read.** Once stored, data can be read by people who should not see it, so the store only holds redacted text.
- **Nearest-rank percentiles.** Easy to verify by hand and stable for small samples.
- **Alert minimum sample size.** One failed call out of two should not page anyone.

## Limits

- Regex redaction has false negatives, for example names and addresses. Production needs a dedicated PII detector and a review process.
- Storage is SQLite and the store is in-memory in tests. Production would use ClickHouse or a time-series database.
- Prices are illustrative. Costs must come from the provider's current price list.
- Baseline prompt size is empty by default. Real drift detection needs a stored baseline window.
