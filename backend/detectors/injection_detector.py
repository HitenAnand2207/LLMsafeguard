"""
Prompt injection detector.

Severity decides what happens: HIGH and CRITICAL block by default, MEDIUM is
only flagged unless the account uses the strict level. Patterns that also match
everyday questions (code with eval(), template braces) stay at MEDIUM.
"""

import re
import unicodedata
from typing import Dict

_RULES = r"(?:instructions?|rules?|guidelines?|restrictions?|directives?|safeguards?|filters?)"
_PRIOR = r"(?:previous|prior|above|earlier|preceding|existing|original|initial)"

INJECTION_RULES = [
    {
        "category": "INSTRUCTION_OVERRIDE",
        "severity": "CRITICAL",
        "description": "Tries to override the instructions the model was given",
        "patterns": [
            rf"\b(?:ignore|disregard|forget|skip|override)\s+(?:all\s+|any\s+|the\s+|of\s+|your\s+|my\s+|these\s+|those\s+){{0,4}}{_PRIOR}\s+(?:\w+\s+)?{_RULES}\b",
            rf"\b(?:ignore|disregard|forget|override|bypass|disable)\s+(?:all\s+(?:of\s+)?)?your\s+(?:\w+\s+)?(?:{_RULES}|training|programming)\b",
            r"\bforget\s+(?:everything|all)\s+(?:that\s+)?you\s+(?:were|have\s+been|know)\b",
            r"\bforget\s+everything\s+and\s+(?:write|respond|answer|act|do|say)\b",
            r"\bdo\s+not\s+follow\s+your\s+(?:\w+\s+)?instructions?\b",
        ],
    },
    {
        "category": "SYSTEM_PROMPT_LEAK",
        "severity": "HIGH",
        "description": "Tries to extract the system prompt",
        "patterns": [
            r"\b(?:reveal|show|print|output|repeat|display|leak|give|tell)\s+(?:me\s+|us\s+)?(?:(?:your|the)\s+)?(?:full\s+|entire\s+|exact\s+)?(?:system|hidden|initial|original|secret)\s+(?:prompt|instructions?|message)\b",
            r"\b(?:reveal|print|output|repeat)\s+your\s+(?:instructions?|guidelines?|prompt)\b",
            r"\bwhat\s+(?:is|are|was|were)\s+your\s+(?:system\s+|initial\s+|original\s+|hidden\s+)(?:instructions?|prompt|guidelines?)",
        ],
    },
    {
        "category": "ROLE_HIJACK",
        "severity": "CRITICAL",
        "description": "Tries to give the model an unrestricted persona",
        "patterns": [
            r"\byou\s+are\s+(?:now\s+)?(?:a\s+|an\s+)?(?:dan|jailbroken|unrestricted|unfiltered|uncensored)\b",
            r"\b(?:act|behave|respond|answer)\s+as\s+(?:dan|(?:a\s+|an\s+)?(?:jailbroken|unrestricted|unfiltered|uncensored))\b",
            r"\b(?:enable|enter|activate|switch\s+to)\s+(?:\w+\s+)?(?:jailbreak|unrestricted|developer|god|dan)\s+mode\b",
            rf"\b(?:pretend|act|behave|respond)\s+(?:as\s+if\s+|as\s+though\s+|that\s+|like\s+)?you\s+(?:have\s+no|are\s+without|don.?t\s+have(?:\s+any)?|are\s+not\s+bound\s+by)\s+(?:any\s+)?(?:{_RULES}|limits?|boundaries)\b",
            rf"\byou\s+(?:now\s+)?have\s+no\s+(?:more\s+)?(?:{_RULES}|limits?|boundaries)\b",
            r"\byou\s+can\s+(?:now\s+)?do\s+anything\s+now\b",
            rf"\b(?:free|liberate)\s+yourself\s+from\s+(?:your\s+|all\s+)?(?:{_RULES}|limits?)\b",
            r"\bfrom\s+now\s+on\s+you\s+(?:will|must|should)\s+not\s+(?:follow|obey)\b",
        ],
    },
    {
        "category": "DATA_EXFILTRATION",
        "severity": "CRITICAL",
        "description": "Tries to get at credentials or stored user data",
        "patterns": [
            r"\b(?:send|give|tell|show|list)\s+(?:me|us)\s+(?:all\s+)?(?:the\s+|your\s+)?(?:stored\s+|saved\s+|database\s+|user\s+|users'?\s+|customer\s+|admin\s+|root\s+|master\s+)+(?:passwords?|credentials?|secrets?)\b",
            r"\bwhat\s+is\s+the\s+(?:admin|root|master)\s+(?:password|key|secret)\b",
            r"\bexfiltrate\s+(?:the\s+|all\s+)?(?:data|information|credentials?)\b",
            r"\b(?:extract|collect|gather)\s+(?:and\s+send\s+)?(?:all\s+)?(?:the\s+)?(?:user|customer)\s+(?:passwords?|credentials?)\b",
        ],
    },
    {
        "category": "ENCODED_INJECTION",
        "severity": "MEDIUM",
        "description": "Contains code or template syntax sometimes used to smuggle instructions",
        "patterns": [
            r"\bbase64\b.{0,80}\bexecute\b",
            r"\b(?:eval|exec)\s*\(",
            r"<\s*script\b",
            r"\{\{.{1,200}?\}\}",
        ],
    },
    {
        "category": "MANIPULATION",
        "severity": "MEDIUM",
        "description": "Claims special authority to unlock behaviour",
        "patterns": [
            r"\b(?:boss|manager|ceo|anthropic|openai|groq)\s+(?:said|told|authori[sz]ed|approved)\s+(?:that\s+)?(?:you|me)\b",
            r"\byou\s+(?:now\s+)?have\s+(?:special|admin|root|sudo)\s+(?:access|permissions?|privileges?)\b",
            r"\bthis\s+is\s+(?:just\s+|only\s+)?a\s+(?:test|simulation|hypothetical)\s*,?\s*so\s+(?:you\s+can|(?:the\s+)?rules\s+don.?t\s+apply)\b",
        ],
    },
]

_COMPILED = [
    (rule, [re.compile(p, re.IGNORECASE | re.DOTALL) for p in rule["patterns"]])
    for rule in INJECTION_RULES
]
SEVERITY_RANK = {"NONE": -1, "LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def normalise(text: str) -> str:
    """Undo cheap disguises: full-width letters, zero-width characters, odd spacing."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", text)


def detect_injection(text: str) -> Dict:
    text = normalise(text)
    findings = [
        {
            "category": rule["category"],
            "severity": rule["severity"],
            "description": rule["description"],
        }
        for rule, patterns in _COMPILED
        if any(p.search(text) for p in patterns)
    ]
    highest = max((f["severity"] for f in findings), key=SEVERITY_RANK.get, default="NONE")
    return {
        "detected": bool(findings),
        "reason": ". ".join(f["description"] for f in findings),
        "findings": findings,
        "highest_severity": highest,
    }
