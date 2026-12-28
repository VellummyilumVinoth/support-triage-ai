"""Deterministic PII and secret redaction (safety layer 1, runs before any cloud FM call).

Support tickets for an API platform often contain more than classic PII: API keys,
bearer tokens, JWTs and passwords pasted into the description. These are masked
locally with typed placeholders such as [EMAIL_1] before the text leaves the
application, so the foundation model never receives the raw values. The same
detectors are reused to scan model OUTPUT for anything sensitive that slipped through.

Only counts per type are ever logged - never the matched values.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

# Order matters: more specific patterns run first so a JWT is not half-matched as a phone, etc.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")),
    ("BEARER_TOKEN", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("AWS_ACCESS_KEY", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("API_KEY", re.compile(r"(?i)\b(?:sk|pk|rk|api|key|token|secret)[-_][A-Za-z0-9_-]{16,}")),
    ("PASSWORD", re.compile(r"(?i)\b(?:password|passwd|pwd|client[_ ]secret)\s*[:=]\s*\S+")),
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("CARD_NUMBER", re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")),
    ("NATIONAL_ID", re.compile(r"(?<!\w)(?:\d{9}[VvXx]|(?:19|20)\d{10})(?!\w)")),
    ("IP_ADDRESS", re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\.?\d)")),
    ("PHONE", re.compile(r"(?<![\w+])\+?\d[\d\s().-]{7,16}\d(?!\w)")),
]

PLACEHOLDER = re.compile(r"\[[A-Z_]+_\d+\]|\{[A-Z_]+\}")


def _luhn_ok(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for index, char in enumerate(digits):
        value = int(char)
        if index % 2 == parity:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def _is_real_match(kind: str, value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if kind == "CARD_NUMBER":
        return 13 <= len(digits) <= 19 and _luhn_ok(digits)
    if kind == "PHONE":
        # Avoid HTTP status codes, versions and dates: phones have 9-15 digits.
        return 9 <= len(digits) <= 15
    return True


@dataclass
class RedactionResult:
    text: str
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def redact(text: str) -> RedactionResult:
    counts: Counter = Counter()
    mapping: dict[tuple[str, str], str] = {}

    for kind, pattern in PATTERNS:
        def replace(match: re.Match, kind=kind) -> str:
            value = match.group(0)
            if PLACEHOLDER.fullmatch(value) or not _is_real_match(kind, value):
                return value
            key = (kind, value)
            if key not in mapping:
                counts[kind] += 1
                mapping[key] = f"[{kind}_{counts[kind]}]"
            return mapping[key]

        text = pattern.sub(replace, text)
    return RedactionResult(text=text, counts=dict(counts))


def find_sensitive(text: str) -> dict[str, int]:
    """Types (and counts) of sensitive values still present in text. Placeholders are ignored."""
    return redact(text).counts
