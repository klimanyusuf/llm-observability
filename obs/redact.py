"""PII redaction before anything is stored. Runs on every prompt and output, on ingest, never later."""
from __future__ import annotations

import re

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[ -]?)?(?:\(?\d{3}\)?[ -]?)\d{3}[ -]?\d{4}(?!\w)")
CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def luhn_ok(digits: str) -> bool:
    total, double = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if double:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        double = not double
    return total % 10 == 0


def _redact_card(m: re.Match) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    if 13 <= len(digits) <= 19 and luhn_ok(digits):
        return "[CARD]"
    return m.group(0)


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Returns redacted text and counts per kind, so dashboards can show how much PII arrived."""
    counts: dict[str, int] = {}

    def sub(pattern, label, s, fn=None):
        def repl(m):
            counts[label] = counts.get(label, 0) + 1
            return fn(m) if fn else f"[{label}]"
        return pattern.sub(repl, s)

    text = sub(EMAIL, "EMAIL", text)
    text = sub(SSN, "SSN", text)
    text = sub(CARD_CANDIDATE, "CARD", text, _redact_card)
    text = sub(PHONE, "PHONE", text)
    return text, counts
