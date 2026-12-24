"""Replaces values with labels, and decides who gets the real values back.

The model only ever sees labels such as [EMAIL_1]. The session holds what each
label stands for, in memory, and fills it in for the person reading the answer
or for a tool that is allowed to have it. Mirrors js/index.js.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable, NamedTuple

from .engine import (
    BLOCK_LEVELS,
    SECRET_TYPES,
    SEVERITIES,
    Finding,
    Report,
    build_rules,
    find_confidential,
    find_injection,
    find_values,
    strip_hidden,
)

LABEL = re.compile(r"\[[A-Z][A-Z0-9_]*_[0-9]+(?:_[a-z0-9]{1,8})?\]")
_PARTIAL_LABEL = re.compile(r"\[[A-Za-z0-9_]{0,60}\Z")
_SECRET_KEY = re.compile(
    r"(?:password|passwd|pwd|secret|api[_-]?key|(?:access|auth|refresh)[_-]?token|private[_-]?key)\Z", re.I
)
# Images, signatures and model reasoning must reach the provider byte for byte.
_OPAQUE = re.compile(r"data:[^,]{0,200};base64,|[A-Za-z0-9+/_-]{1000,}={0,2}\Z")
_OPAQUE_KEYS = {"signature", "thoughtSignature", "thought_signature", "encrypted_content"}
_OPAQUE_TYPES = {"thinking", "redacted_thinking", "image", "audio", "input_audio"}
_LINK_OPENERS = [("](<", ">"), ('src="', '"'), ("src='", "'"), ('href="', '"'), ("href='", "'")]


class Held(NamedTuple):
    """A label that was not filled in, and why."""

    label: str
    type: str
    tool: str | None
    reason: str  # "policy" or "link"


class Released(NamedTuple):
    args: Any
    held: list[Held]


def _in_link(before: str) -> bool:
    """Would text added here become part of a web address?

    An injected prompt can ask the model to answer with an image whose address
    contains your data; showing the answer would then send it to the attacker.
    """
    line = before[before.rfind("\n") + 1 :].replace("\\", "/")
    word = re.search(r"\S*\Z", line).group().lower()
    if "//" in word or "](" in word or re.search(r"(?:src|href)=", word):
        return True
    lowered = line.lower()
    for opener, closer in _LINK_OPENERS:
        at = lowered.rfind(opener)
        if at >= 0 and closer not in lowered[at + len(opener) :]:
            return True
    return False


def _open_json_string(raw: str) -> str:
    """The decoded contents of the string that is still open at the end of raw JSON."""
    rest = re.sub(r'"(?:[^"\\]|\\.)*"', "", raw, flags=re.S)
    rest = rest[rest.rfind('"') + 1 :]
    try:
        return json.loads(f'"{rest}"', strict=False)
    except ValueError:
        return rest


class Restorer:
    """Fills labels in while text streams through, even when one is split across chunks."""

    def __init__(self, session: Session, tool: str | None = None, is_json: bool = False):
        self._session, self._tool, self._json = session, tool, is_json
        self._seen: list[str] = []
        self._pending = ""

    def feed(self, chunk: str) -> str:
        text = self._pending + chunk
        partial = _PARTIAL_LABEL.search(text)
        cut = partial.start() if partial else len(text)
        self._pending = text[cut:]
        return self._fill(text[:cut])

    def flush(self) -> str:
        rest, self._pending = self._pending, ""
        return self._fill(rest)

    def _fill(self, text: str) -> str:
        out, cursor = [], 0
        for match in LABEL.finditer(text):
            before = text[cursor : match.start()]
            out.append(before)
            self._seen.append(before)
            cursor = match.end()
            label = match.group()
            if label in self._session.vault:
                seen = "".join(self._seen)
                self._seen = [seen]
                context = _open_json_string(seen) if self._json else seen
                if self._session._may_fill(label, self._tool, context):
                    value = str(self._session.vault[label])
                    out.append(json.dumps(value, ensure_ascii=False)[1:-1] if self._json else value)
                    self._seen.append(label)
                    continue
            out.append(label)
            self._seen.append(label)
        out.append(text[cursor:])
        self._seen.append(text[cursor:])
        return "".join(out)


class Session:
    """One conversation. The same value always gets the same label within it."""

    def __init__(self, guard: Safeguard, tag: str = ""):
        self.guard = guard
        self.vault: dict[str, Any] = {}
        self.held: list[Held] = []
        self._kinds: dict[str, str] = {}
        self._suffix = f"_{tag}" if tag else ""
        self._labels: dict[tuple[str, str], str] = {}
        self._counts: dict[str, int] = {}

    @property
    def counts(self) -> dict[str, int]:
        """How many different values of each type are hidden."""
        totals: dict[str, int] = {}
        for kind, _ in self._labels:
            totals[kind] = totals.get(kind, 0) + 1
        return totals

    def export(self) -> dict:
        """The labels and real values, for keeping a conversation elsewhere. Store it like a password."""
        return {"tag": self._suffix[1:], "values": [[k, self._kinds[k], v] for k, v in self.vault.items()]}

    def _label(self, kind: str, value: Any, text: str = "") -> str:
        key = (kind, str(value))
        if key not in self._labels:
            while True:
                self._counts[kind] = self._counts.get(kind, 0) + 1
                label = f"[{kind}_{self._counts[kind]}{self._suffix}]"
                if label not in text:  # the text may already contain this label by chance
                    break
            self._labels[key] = label
            self.vault[label] = value
            self._kinds[label] = kind
        return self._labels[key]

    def protect(self, data: Any) -> Any:
        """Replace sensitive values in a text, a list of messages or any nested data."""
        if isinstance(data, str):
            return self._protect_text(data)
        if isinstance(data, (list, tuple)):
            return [self.protect(item) for item in data]
        if isinstance(data, dict):
            if data.get("type") in _OPAQUE_TYPES:
                return data
            return {self.protect(key): self._protect_item(key, value) for key, value in data.items()}
        if isinstance(data, int) and not isinstance(data, bool) and len(str(data)) >= 9:
            text = str(data)
            found = self.guard.find(text)
            if found and (found[0].start, found[0].end) == (0, len(text)):
                return self._label(found[0].type, data)
        return data

    def _protect_item(self, key: Any, value: Any) -> Any:
        if key in _OPAQUE_KEYS:
            return value
        if isinstance(value, str) and value:
            if key == "arguments":  # tool calls carry their arguments as JSON text
                try:
                    parsed = json.loads(value)
                except ValueError:
                    parsed = None
                if isinstance(parsed, (dict, list)):
                    safe = self.protect(parsed)
                    return value if safe == parsed else json.dumps(safe, ensure_ascii=False, separators=(",", ":"))
            if (
                _SECRET_KEY.search(str(key))
                and not LABEL.fullmatch(value)
                and "PASSWORD" not in self.guard.ignore
                and value not in self.guard.allow
            ):
                return self._label("PASSWORD", value)
        return self.protect(value)

    def _protect_text(self, text: str) -> str:
        if _OPAQUE.match(text):
            return text
        text = strip_hidden(text)
        out, cursor = [], 0
        for match in self.guard.find(text):
            out += [text[cursor : match.start], self._label(match.type, text[match.start : match.end], text)]
            cursor = match.end
        return "".join(out) + text[cursor:]

    def restore(self, data: Any) -> Any:
        """Fill labels back in for the person reading the answer. Labels inside links stay."""
        return self._walk(data, None)

    def release(self, tool: str, args: Any, allow: Iterable[str] | None = None) -> Released:
        """Fill labels in for a tool, but only with the types that tool may have.

        `allow` overrides the `tools` setting for this call. With neither, a tool
        gets everything except credentials and anything inside a link.
        """
        before = len(self.held)
        permitted = None if allow is None else set(allow)
        return Released(self._walk(args, tool, permitted), self.held[before:])

    def stream(self, tool: str | None = None, json: bool = False) -> Restorer:
        """Like restore, for an answer that arrives in pieces: feed() each one, then flush().

        Set `tool` and `json` for tool arguments that stream in as JSON text.
        """
        return Restorer(self, tool, json)

    def _walk(self, data: Any, tool: str | None, permitted: set | None = None) -> Any:
        if isinstance(data, str):
            if LABEL.fullmatch(data) and data in self.vault:
                return self.vault[data] if self._may_fill(data, tool, "", permitted) else data
            out, cursor = [], 0
            for match in LABEL.finditer(data):
                label = match.group()
                if label in self.vault and self._may_fill(label, tool, data[: match.start()], permitted):
                    out += [data[cursor : match.start()], str(self.vault[label])]
                    cursor = match.end()
            return "".join(out) + data[cursor:]
        if isinstance(data, (list, tuple)):
            return [self._walk(item, tool, permitted) for item in data]
        if isinstance(data, dict):
            return {self._walk(k, tool, permitted): self._walk(v, tool, permitted) for k, v in data.items()}
        return data

    def _may_fill(self, label: str, tool: str | None, before: str, permitted: set | None = None) -> bool:
        kind = self._kinds[label]
        if tool is not None and permitted is None:
            rule = self.guard.tools.get(tool, self.guard.tools.get("*"))
            permitted = None if rule is None else set(rule)
        if permitted is not None:
            reason = None if kind in permitted else "policy"
        elif tool is not None and kind in self.guard.secrets:
            reason = "policy"
        else:
            reason = "link" if _in_link(before) else None
        if reason:
            self.held.append(Held(label, kind, tool, reason))
        return reason is None


class Safeguard:
    """Settings shared by many conversations.

    tools   which types each tool may receive: {"send_email": ["EMAIL"], "*": []}
    ignore  built-in types to leave alone: ["IP_ADDRESS"]
    allow   exact values that are never hidden: ["support@example.com"]
    custom  your own types: [{"type": "EMPLOYEE_ID", "pattern": "EMP-\\\\d{6}"},
            {"type": "CUSTOMER", "values": ["Acme Corp"], "secret": True}]
    block   which injection findings give the outcome "blocked": high, medium or never
    """

    def __init__(self, *, tools: dict | None = None, ignore: Iterable[str] = (), allow: Iterable[str] = (),
                 custom: Iterable[dict] = (), block: str = "high"):
        if block not in BLOCK_LEVELS:
            raise ValueError(f"block must be one of {', '.join(BLOCK_LEVELS)}, not {block!r}")
        custom = list(custom)
        self.tools, self.ignore, self.allow, self.block = tools or {}, frozenset(ignore), frozenset(allow), block
        self.secrets = SECRET_TYPES | {rule["type"] for rule in custom if rule.get("secret")}
        self._rules = build_rules(self.ignore, custom)
        known = {rule["type"] for rule, _ in self._rules} | self.ignore | SECRET_TYPES
        for tool, types in self.tools.items():
            if isinstance(types, str) or set(types) - known:
                raise ValueError(f"The types for the tool {tool!r} must be a list of known types, not {types!r}")

    @classmethod
    def from_file(cls, path: str | Path) -> Safeguard:
        settings = json.loads(Path(path).read_text(encoding="utf-8"))
        for name in ("$schema", "upstreams", "exclude"):  # used by the proxy and the scanner
            settings.pop(name, None)
        return cls(**settings)

    def session(self, tag: str = "") -> Session:
        return Session(self, tag)

    def load(self, data: dict) -> Session:
        """Continue a conversation saved with Session.export()."""
        session = Session(self, data.get("tag", ""))
        for label, kind, value in data["values"]:
            session.vault[label], session._kinds[label] = value, kind
            session._labels[kind, str(value)] = label
            number = re.match(r"[0-9]+", label[len(kind) + 2 :])
            session._counts[kind] = max(session._counts.get(kind, 0), int(number.group()))
        return session

    def find(self, text: str) -> list:
        return find_values(text, self._rules, self.allow)

    def is_blocked(self, findings: list[Finding]) -> bool:
        return any(SEVERITIES.index(f.severity) >= BLOCK_LEVELS[self.block] for f in findings)

    def scan(self, text: str) -> Report:
        """Look at one text without keeping anything."""
        injection, confidential = find_injection(text), find_confidential(text)
        values = self.find(text)
        if self.is_blocked(injection):
            outcome = "blocked"
        elif injection or confidential:
            outcome = "flagged"
        else:
            outcome = "redacted" if values else "passed"
        return Report(outcome, self.session().protect(text), values, injection, confidential)
