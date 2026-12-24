"""Finds sensitive values and injected instructions. Mirrors js/index.js: change both together.

Every pattern lives in rules.json, which both languages share, and
tests/cases.json checks that they give the same answers.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

RULES = json.loads((Path(__file__).parent / "rules.json").read_text(encoding="utf-8"))
SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
BLOCK_LEVELS = {"never": 9, "high": 2, "medium": 1}


def _digits(text: str) -> str:
    return re.sub(r"[^0-9]", "", text)


def _card(text: str) -> bool:
    digits = _digits(text)
    if len(digits) == 16:  # a mistyped card number is still hidden
        return True
    total = 0
    for index, char in enumerate(reversed(digits)):
        digit = int(char) * (1 + index % 2)
        total += digit - 9 if digit > 9 else digit
    return total % 10 == 0


def _iban(text: str) -> bool:
    compact = text.replace(" ", "")
    return int("".join(str(int(c, 36)) for c in compact[4:] + compact[:4])) % 97 == 1


VALIDATORS = {
    "card": _card,
    "iban": _iban,
    "ipv4": lambda text: all(int(p) < 256 and (p == "0" or p[0] != "0") for p in text.split(".")),
    "phone": lambda text: 8 <= len(_digits(text)) <= 15,
}


def _compile(pattern: str, flags: str = "") -> re.Pattern:
    # ASCII makes \w, \d and \b mean what they mean in JavaScript.
    options = re.ASCII
    options |= re.IGNORECASE if "i" in flags else 0
    options |= re.DOTALL if "s" in flags else 0
    return re.compile(pattern.replace("(?<value>", "(?P<value>"), options)


def _compile_group(rules: list[dict]) -> list[tuple[dict, list[re.Pattern]]]:
    return [(rule, [_compile(p, "is") for p in rule["patterns"]]) for rule in rules]


_VALUES = [(rule, _compile(rule["pattern"], rule.get("flags", ""))) for rule in RULES["values"]]
_INJECTION = _compile_group(RULES["injection"])
_CONFIDENTIAL = _compile_group(RULES["confidential"])
_LOOKALIKES = str.maketrans(RULES["lookalikes"])
_SPACES = re.compile("[\u00a0\u2000-\u200a\u202f\u205f\u3000]")
_FLAG_EMOJI = re.compile("\U0001f3f4[\U000e0020-\U000e007e]{1,7}\U000e007f")
_TAGS = re.compile("[\U000e0020-\U000e007e]+")
_BASE64 = re.compile(r"[A-Za-z0-9+/]{24,4000}={0,2}")
SECRET_TYPES = {rule["type"] for rule in RULES["values"] if rule.get("secret")}


@dataclass(frozen=True)
class Match:
    """A sensitive value found in a text."""

    type: str
    start: int
    end: int


@dataclass(frozen=True)
class Finding:
    """A sign of prompt injection, or a confidentiality marking."""

    category: str
    severity: str
    description: str


@dataclass(frozen=True)
class Report:
    outcome: str  # passed, redacted, flagged or blocked
    text: str  # the text with sensitive values replaced by labels
    values: list[Match]
    injection: list[Finding]
    confidential: list[Finding]


def _plain(text: str) -> str:
    """Undo cheap disguises: full-width letters, lookalikes, zero-width characters."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", text.translate(_LOOKALIKES))


def _readings(text: str) -> list[str]:
    """The text as a person sees it, plus any instructions encoded inside it."""
    readings = [_plain(text)]
    for match in list(_BASE64.finditer(text))[:50]:
        body = match.group().rstrip("=")
        try:
            decoded = base64.b64decode(body + "=" * (-len(body) % 4)).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            continue
        readings.append(_plain(decoded))
    return readings


def _search(groups: list, readings: list[str]) -> list[Finding]:
    return [
        Finding(rule["category"], rule.get("severity", "MEDIUM"), rule["description"])
        for rule, patterns in groups
        if any(p.search(reading) for p in patterns for reading in readings)
    ]


def find_injection(text: str) -> list[Finding]:
    """Signs that the text is trying to give the model instructions."""
    found = []
    hidden = "".join(
        chr(ord(c) - 0xE0000) for run in _TAGS.findall(_FLAG_EMOJI.sub("", text)) for c in run
    )
    readings = _readings(text)
    if hidden:
        found.append(Finding("HIDDEN_TEXT", "HIGH", "Contains invisible characters that spell out text"))
        readings.append(_plain(hidden))
    return found + _search(_INJECTION, readings)


def strip_hidden(text: str) -> str:
    """Remove invisible characters that spell out text. Flag emoji use some, so those stay."""
    if not _TAGS.search(text):
        return text
    flags = _FLAG_EMOJI.findall(text)
    return "".join(
        _TAGS.sub("", part) + (flags[i] if i < len(flags) else "") for i, part in enumerate(_FLAG_EMOJI.split(text))
    )


def find_confidential(text: str) -> list[Finding]:
    return _search(_CONFIDENTIAL, [_plain(text)])


def find_values(text: str, rules: list, allow: frozenset = frozenset()) -> list[Match]:
    text = _SPACES.sub(" ", text)
    hits, exact = [], []
    for priority, (rule, pattern) in enumerate(rules):
        named = "value" in pattern.groupindex
        validate = VALIDATORS.get(rule.get("validate"))
        for match in pattern.finditer(text):
            start, end = match.span("value" if named else 0)
            if start == end or text[start:end] in allow:
                continue
            if validate and not validate(text[start:end]):
                continue
            # In a database address, "password@host" looks like an email address; it is not.
            if any(start < e and s < end for s, e in exact):
                continue
            if rule.get("exact"):
                exact.append((start, end))
            hits.append((start, end, priority, rule["type"]))
    # Overlaps become one match covering both, named by the earlier rule, so no
    # part of a value is left behind.
    hits.sort()
    merged: list[tuple] = []
    for hit in hits:
        if merged and hit[0] < merged[-1][1]:
            last = merged[-1]
            name = min(last[2:], hit[2:])
            merged[-1] = (last[0], max(last[1], hit[1]), *name)
        else:
            merged.append(hit)
    return [Match(kind, start, end) for start, end, _, kind in merged]


def build_rules(ignore=(), custom=()) -> list:
    """Custom rules come first, so they win over the built-in ones."""
    known = {rule["type"] for rule in RULES["values"]}
    unknown = set(ignore) - known
    if unknown:
        raise ValueError(f"Unknown type in ignore: {', '.join(sorted(unknown))}. Known: {', '.join(sorted(known))}")
    rules = []
    for rule in custom:
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,30}", rule.get("type", "")):
            raise ValueError(f"A custom type must look like EMPLOYEE_ID, not {rule.get('type')!r}")
        if rule.get("values"):
            words = sorted(rule["values"], key=len, reverse=True)
            pattern = r"(?<!\w)(?:" + "|".join(re.escape(w) for w in words) + r")(?!\w)"
            rules.append((rule, _compile(pattern, "i")))
        elif rule.get("pattern"):
            rules.append((rule, _compile(rule["pattern"], rule.get("flags", ""))))
        else:
            raise ValueError(f"The custom rule {rule['type']} needs a pattern or a list of values")
    return rules + [pair for pair in _VALUES if pair[0]["type"] not in ignore]
