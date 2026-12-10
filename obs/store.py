"""Span store. Prompts and outputs are redacted before insert; raw content is never persisted."""
from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass, asdict

from .redact import redact


@dataclass(frozen=True)
class Span:
    trace_id: str
    span_id: str
    tenant: str
    model: str
    name: str            # e.g. "llm.call", "tool.search"
    started_at: float
    latency_ms: float
    input_tokens: int
    output_tokens: int
    status: str          # "ok" | "error"
    prompt: str = ""
    output: str = ""


class SpanStore:
    def __init__(self, path: str = ":memory:") -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS spans (
                span_id TEXT PRIMARY KEY, trace_id TEXT, tenant TEXT, model TEXT, name TEXT,
                started_at REAL, latency_ms REAL, input_tokens INTEGER, output_tokens INTEGER,
                status TEXT, prompt TEXT, output TEXT)"""
        )
        self._conn.execute("CREATE INDEX IF NOT EXISTS spans_tenant_time ON spans(tenant, started_at)")

    def ingest(self, spans: list[Span]) -> dict:
        pii_counts: dict[str, int] = {}
        rows = []
        for s in spans:
            prompt, c1 = redact(s.prompt)
            output, c2 = redact(s.output)
            for k, v in {**c1, **c2}.items():
                pii_counts[k] = pii_counts.get(k, 0) + v
            rows.append((s.span_id, s.trace_id, s.tenant, s.model, s.name, s.started_at, s.latency_ms,
                         s.input_tokens, s.output_tokens, s.status, prompt, output))
        with self._lock:
            self._conn.executemany("INSERT OR REPLACE INTO spans VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            self._conn.commit()
        return {"stored": len(rows), "pii_redacted": pii_counts}

    def query(self, tenant: str, since: float) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM spans WHERE tenant = ? AND started_at >= ? ORDER BY started_at",
                (tenant, since)).fetchall()
        return [dict(r) for r in rows]
