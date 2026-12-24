"""
PII and credential patterns.

Rules run in priority order against the ORIGINAL text. Matches become spans, so
one rule can never corrupt the input of the next, and overlapping matches are
merged rather than leaving part of a secret behind (see engine.py).

Optional rule fields:
    flags     regex flags (default: none, i.e. case-sensitive)
    group     which group holds the sensitive part (default: whole match)
    validate  extra check on the matched text
"""

import ipaddress
import re


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _luhn(text: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(_digits(text))):
        digit = int(char)
        if index % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def _card(text: str) -> bool:
    # Any 16-digit number counts, so a mistyped card is still hidden.
    return len(_digits(text)) == 16 or _luhn(text)


def _ip(text: str) -> bool:
    try:
        ipaddress.IPv4Address(text)
        return True
    except ValueError:
        return False


PII_PATTERNS = [
    {
        "type": "API_KEY",
        "pattern": r"\b(?:"
        r"sk-(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{16,}"  # OpenAI, Anthropic
        r"|(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"  # Stripe
        r"|AIza[0-9A-Za-z_-]{35}"  # Google
        r"|(?:AKIA|ASIA)[0-9A-Z]{16}"  # AWS
        r"|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,}"
        r"|gsk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
        r")",
        "replacement": "[API_KEY_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "PASSWORD",
        # "password: x", "pwd=x", and "password is x" when x looks like a password
        "pattern": r"\b(?:password|passwd|passcode|pwd)[\"']?\s*"
        r"(?:[=:]\s*[\"']?[^\s\"',;}]+"
        r"|is\s+[\"']?(?=[^\s\"']*(?:\d|[#@!$%^&*][^\s\"'.,!?]))[^\s\"',;}]+)",
        "flags": re.IGNORECASE,
        "replacement": "[PASSWORD_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "EMAIL",
        "pattern": r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){0,6}\.[A-Za-z]{2,24}\b",
        "replacement": "[EMAIL_REDACTED]",
        "severity": "HIGH",
    },
    {
        "type": "CREDIT_CARD",
        "pattern": r"(?<![\d.])(?:\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}|3[47]\d{2}[ -]?\d{6}[ -]?\d{5}|\d{13,19})(?!\d)",
        "validate": _card,
        "replacement": "[CREDIT_CARD_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "SSN",
        "pattern": r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])",
        "replacement": "[SSN_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "BANK_ACCOUNT",
        "pattern": r"\b(?:account|acct|a/c)(?:\s+(?:number|no\.?|num))?\s*(?:is|[:#=-])?\s*(\d{9,18})\b",
        "flags": re.IGNORECASE,
        "group": 1,
        "replacement": "[BANK_ACCOUNT_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "AADHAAR",
        "pattern": r"(?<![\w+-])\d{4}([ -]?)\d{4}\1\d{4}(?![\w-])",
        "replacement": "[AADHAAR_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "PHONE_NUMBER",
        "pattern": r"(?<!\w)(?<!\d\.)(?:"
        r"\+\d{1,3}(?:[ .-]?\(?\d{2,5}\)?){2,4}"
        r"|(?:\d{1,3}[ .-])?\(?\d{3}\)?[ .-]\d{3}[ .-]?\d{4}"
        r"|(?:\d{1,3}[ -])?\d{10}"  # no dot here, or decimals would match
        r"|\d{5}[ -]\d{5}"
        r")(?!\w)",
        "validate": lambda text: 8 <= len(_digits(text)) <= 15,
        "replacement": "[PHONE_REDACTED]",
        "severity": "HIGH",
    },
    {
        "type": "DATE_OF_BIRTH",
        "pattern": r"\b(?:DOB|date of birth|born on)(?:\s+is)?[:\s]+\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b",
        "flags": re.IGNORECASE,
        "replacement": "[DOB_REDACTED]",
        "severity": "HIGH",
    },
    {
        "type": "PAN_CARD",
        "pattern": r"\b[A-Z]{5}\d{4}[A-Z]\b",
        "replacement": "[PAN_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "PASSPORT",
        "pattern": r"\b[A-Z]{1,2}\d{6,9}\b",
        "replacement": "[PASSPORT_REDACTED]",
        "severity": "CRITICAL",
    },
    {
        "type": "IP_ADDRESS",
        "pattern": r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w]|\.\d)",
        "validate": _ip,
        "replacement": "[IP_REDACTED]",
        "severity": "MEDIUM",
    },
]
