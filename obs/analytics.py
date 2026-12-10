"""Aggregates and alert rules over stored spans."""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

# USD per 1K tokens (input, output). Illustrative prices; update from the provider's price list.
PRICES = {"default": (0.0005, 0.0015)}


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile: simple, deterministic, and easy to verify by hand."""
    if not values:
        return 0.0
    s = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(s)))
    return s[rank - 1]


def summarize(spans: list[dict]) -> dict:
    by_model: dict[str, list[dict]] = {}
    for s in spans:
        by_model.setdefault(s["model"], []).append(s)
    out = {}
    for model, rows in by_model.items():
        lat = [r["latency_ms"] for r in rows]
        errors = sum(1 for r in rows if r["status"] == "error")
        inp = sum(r["input_tokens"] for r in rows)
        outp = sum(r["output_tokens"] for r in rows)
        pin, pout = PRICES.get(model, PRICES["default"])
        out[model] = {
            "calls": len(rows),
            "error_rate": round(errors / len(rows), 4),
            "p50_ms": percentile(lat, 50),
            "p95_ms": percentile(lat, 95),
            "input_tokens": inp,
            "output_tokens": outp,
            "est_cost_usd": round(inp / 1000 * pin + outp / 1000 * pout, 6),
            "mean_prompt_tokens": round(statistics.fmean(r["input_tokens"] for r in rows), 1),
        }
    return out


@dataclass(frozen=True)
class Alert:
    rule: str
    model: str
    detail: str


def evaluate_alerts(current: dict, baseline_prompt_tokens: dict[str, float],
                    max_error_rate: float = 0.05, max_p95_ms: float = 2000.0,
                    prompt_drift_ratio: float = 1.5) -> list[Alert]:
    alerts: list[Alert] = []
    for model, s in current.items():
        if s["calls"] >= 20 and s["error_rate"] > max_error_rate:
            alerts.append(Alert("error_rate", model, f"{s['error_rate']:.1%} > {max_error_rate:.0%}"))
        if s["p95_ms"] > max_p95_ms:
            alerts.append(Alert("latency_p95", model, f"p95 {s['p95_ms']}ms > {max_p95_ms}ms"))
        base = baseline_prompt_tokens.get(model)
        if base and s["mean_prompt_tokens"] / base > prompt_drift_ratio:
            alerts.append(Alert("prompt_drift", model,
                                f"mean prompt {s['mean_prompt_tokens']} vs baseline {base}"))
    return alerts
