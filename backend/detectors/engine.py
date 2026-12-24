"""Runs every detector over a piece of text and returns one combined result."""

import re
from dataclasses import dataclass, field

from detectors.confidential_detector import REDACTABLE_PATTERNS, flag_confidential
from detectors.injection_detector import SEVERITY_RANK, detect_injection
from detectors.pii_detector import PII_PATTERNS

_RULES = [(rule, re.compile(rule["pattern"], rule.get("flags", 0))) for rule in REDACTABLE_PATTERNS + PII_PATTERNS]


@dataclass
class Span:
    start: int
    end: int
    rule: dict


@dataclass
class ScanResult:
    original: str
    sanitized: str
    spans: list[Span] = field(default_factory=list)
    injection: dict = field(default_factory=dict)
    confidential: list[dict] = field(default_factory=list)


def _find_spans(text: str) -> list[Span]:
    spans: list[Span] = []
    for rule, pattern in _RULES:
        for match in pattern.finditer(text):
            start, end = match.span(rule.get("group", 0))
            if rule.get("validate") and not rule["validate"](text[start:end]):
                continue
            # The earlier rule names a merged span, but it grows to cover both matches.
            touching = [s for s in spans if s.start < end and start < s.end]
            if touching:
                keep = touching[0]
                keep.start = min(start, *(s.start for s in touching))
                keep.end = max(end, *(s.end for s in touching))
                spans = [s for s in spans if s is keep or s not in touching]
            else:
                spans.append(Span(start, end, rule))
    return sorted(spans, key=lambda s: s.start)


def redact(text: str) -> tuple[str, list[Span]]:
    spans = _find_spans(text)
    out, cursor = [], 0
    for span in spans:
        out += [text[cursor : span.start], span.rule["replacement"]]
        cursor = span.end
    return "".join(out) + text[cursor:], spans


def scan(text: str) -> ScanResult:
    sanitized, spans = redact(text)
    return ScanResult(
        original=text,
        sanitized=sanitized,
        spans=spans,
        # On the original: redaction could otherwise swallow part of an attack.
        injection=detect_injection(text),
        confidential=flag_confidential(text),
    )


def should_block_injection(injection: dict, block_level: str) -> bool:
    threshold = "MEDIUM" if block_level == "strict" else "HIGH"
    return SEVERITY_RANK[injection["highest_severity"]] >= SEVERITY_RANK[threshold]
