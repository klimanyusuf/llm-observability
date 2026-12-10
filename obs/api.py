import time
from dataclasses import asdict

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

from .analytics import evaluate_alerts, summarize
from .store import Span, SpanStore

API_KEYS = {"ingest-acme": "acme"}  # replace with a secret store in production
BASELINE_PROMPT_TOKENS: dict[str, float] = {}  # set from a trailing 7-day window in production

store = SpanStore()
app = FastAPI(title="LLM observability", version="0.1.0")


def tenant_of(x_api_key: str = Header(default="")) -> str:
    t = API_KEYS.get(x_api_key)
    if t is None:
        raise HTTPException(status_code=401, detail="unknown API key")
    return t


class SpanIn(BaseModel):
    trace_id: str = Field(min_length=1, max_length=64)
    span_id: str = Field(min_length=1, max_length=64)
    model: str = "default"
    name: str = "llm.call"
    started_at: float | None = None
    latency_ms: float = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    status: str = Field(pattern="^(ok|error)$")
    prompt: str = Field(default="", max_length=50_000)
    output: str = Field(default="", max_length=50_000)


class BatchIn(BaseModel):
    spans: list[SpanIn] = Field(min_length=1, max_length=500)


@app.post("/v1/spans", status_code=202)
def ingest(body: BatchIn, tenant: str = Depends(tenant_of)) -> dict:
    spans = [Span(s.trace_id, s.span_id, tenant, s.model, s.name,
                  s.started_at or time.time(), s.latency_ms, s.input_tokens, s.output_tokens,
                  s.status, s.prompt, s.output) for s in body.spans]
    return store.ingest(spans)


@app.get("/v1/stats")
def stats(window_s: int = Query(default=3600, ge=60, le=86400), tenant: str = Depends(tenant_of)) -> dict:
    return summarize(store.query(tenant, time.time() - window_s))


@app.get("/v1/alerts")
def alerts(window_s: int = Query(default=3600, ge=60, le=86400), tenant: str = Depends(tenant_of)) -> list[dict]:
    current = summarize(store.query(tenant, time.time() - window_s))
    return [asdict(a) for a in evaluate_alerts(current, BASELINE_PROMPT_TOKENS)]
