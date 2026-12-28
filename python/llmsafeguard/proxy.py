"""A local proxy: point an app's base URL here and its prompts are protected.

The path picks the provider (http://127.0.0.1:4141/openai/v1/...). The app's own
API key passes straight through. Prompts are never written anywhere.
"""

from __future__ import annotations

import gzip
import http.client
import json
import secrets
import sys
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Iterator
from urllib.parse import urlsplit

from .engine import find_injection
from .session import Restorer, Safeguard, Session

UPSTREAMS = {
    "openai": "https://api.openai.com",
    "anthropic": "https://api.anthropic.com",
    "gemini": "https://generativelanguage.googleapis.com",
    "groq": "https://api.groq.com",
    "mistral": "https://api.mistral.ai",
    "openrouter": "https://openrouter.ai",
    "ollama": "http://127.0.0.1:11434",
}
MAX_BODY = 64 * 1024 * 1024
TIMEOUT = 600
# Everything a person, a document or a tool wrote. Settings such as `model` are left alone.
# The fixed parts come first, so their labels stay the same as a conversation grows.
CONTENT_FIELDS = ("system", "instructions", "messages", "input", "prompt", "suffix", "contents", "query", "documents")
DEVELOPER_FIELDS = ("system", "instructions")  # written by the app itself
TRUSTED_ROLES = {"system", "developer", "assistant"}
REASONING_TYPES = {"thinking", "redacted_thinking", "reasoning", "reasoning_text", "summary_text"}
HOP_HEADERS = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
    "transfer-encoding", "upgrade", "host", "content-length", "accept-encoding", "content-encoding",
}


def _outside_text(node: Any) -> Iterator[str]:
    """Text the model should not take orders from: user messages and tool results."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for item in node:
            yield from _outside_text(item)
    elif isinstance(node, dict) and node.get("role") not in TRUSTED_ROLES:
        for value in node.values():
            yield from _outside_text(value)


class Conversations:
    """Sessions for APIs that keep the history on the provider's side.

    Most requests carry the whole conversation, so labels are worked out afresh
    each time. With `previous_response_id` they do not, so the session is kept.
    """

    def __init__(self, guard: Safeguard, limit: int = 1000):
        self._guard, self._limit = guard, limit
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def open(self, body: dict) -> Session:
        earlier = body.get("previous_response_id") or body.get("conversation")
        if not earlier:
            return self._guard.session()
        with self._lock:
            known = self._sessions.get(_id_of(earlier))
        # A tag keeps new labels apart from any that an unknown history already uses.
        return known or self._guard.session(secrets.token_hex(2))

    def keep(self, key: Any, session: Session) -> None:
        key = _id_of(key)
        if key:
            with self._lock:
                self._sessions[key] = session
                self._sessions.move_to_end(key)
                while len(self._sessions) > self._limit:
                    self._sessions.popitem(last=False)


def _id_of(value: Any) -> str:
    return str(value.get("id", "")) if isinstance(value, dict) else str(value or "")


def restore_body(node: Any, session: Session, names: dict | None = None) -> Any:
    """Fill labels in throughout a complete response. Tool calls follow the tool rules."""
    if isinstance(node, list):
        return [restore_body(item, session, names) for item in node]
    if isinstance(node, str):
        return session.restore(node)
    if not isinstance(node, dict) or node.get("type") in REASONING_TYPES:
        return node
    kind = str(node.get("type", ""))
    tool = node.get("name") or (names or {}).get(node.get("item_id"), "")
    if kind.endswith("_call") and "arguments" not in node:  # custom, shell and other built-in tools
        return session.release(tool or kind, node).args
    out = {}
    for key, value in node.items():
        if (key == "input" and ("tool" in kind)) or (key in ("arguments", "args") and not isinstance(value, str)):
            out[key] = session.release(tool, value).args
        elif key == "arguments":
            stream = Restorer(session, tool, is_json=True)
            out[key] = stream.feed(value) + stream.flush()
        elif key in ("reasoning", "reasoning_content", "reasoning_details", "encrypted_content"):
            out[key] = value
        else:
            out[key] = restore_body(value, session, names)
    return out


class StreamRestorer:
    """Rewrites the events of a streamed answer (chat completions, responses, messages)."""

    def __init__(self, session: Session):
        self.session = session
        self.response_id = None
        self._open: dict[Any, Restorer] = {}
        self._last: dict[Any, dict] = {}
        self._names: dict[str, str] = {}

    def _stream(self, key: Any, tool: str | None = None) -> Restorer:
        if key not in self._open:
            self._open[key] = Restorer(self.session, tool, is_json=tool is not None)
        return self._open[key]

    def event(self, data: dict) -> list[dict]:
        """The events to send on for one event received."""
        if isinstance(data.get("choices"), list):
            return [self._chat(data)]
        kind = data.get("type")
        if not isinstance(kind, str):
            return [restore_body(data, self.session)]
        if kind.startswith("response."):
            return self._responses(kind, data)
        return self._messages(kind, data)

    def _chat(self, data: dict) -> dict:
        for choice in data["choices"]:
            index = choice.get("index", 0)
            if isinstance(choice.get("text"), str):  # the older completions API
                stream = self._stream((index, "text"))
                choice["text"] = stream.feed(choice["text"]) + (stream.flush() if choice.get("finish_reason") else "")
                continue
            delta = choice.get("delta")
            if not isinstance(delta, dict):
                continue
            if isinstance(delta.get("content"), str):
                delta["content"] = self._stream((index, "text")).feed(delta["content"])
            for call in delta.get("tool_calls") or []:
                function = call.get("function") or {}
                key = (index, "tool", call.get("index", 0))
                if key not in self._open:
                    self._stream(key, function.get("name") or "")
                if isinstance(function.get("arguments"), str):
                    function["arguments"] = self._stream(key).feed(function["arguments"])
            if choice.get("finish_reason"):
                rest = self._open[(index, "text")].flush() if (index, "text") in self._open else ""
                if rest:
                    delta["content"] = (delta.get("content") or "") + rest
        return data

    def _delta(self, key: Any, data: dict, holder: dict, field: str, tool: str | None) -> list[dict]:
        holder[field] = self._stream(key, tool).feed(holder[field])
        self._last[key] = data
        return [data]

    def _close(self, key: Any, holder: str | None, field: str) -> list[dict]:
        """An extra event for text still held back when a block ends."""
        stream, last = self._open.pop(key, None), self._last.pop(key, None)
        rest = stream.flush() if stream else ""
        if not rest or not last:
            return []
        if holder:
            return [{**last, holder: {**last[holder], field: rest}}]
        return [{**last, field: rest}]

    def _messages(self, kind: str, data: dict) -> list[dict]:
        index = data.get("index", 0)
        if kind == "content_block_start":
            block = data.get("content_block") or {}
            if "tool_use" in str(block.get("type")):
                self._stream(index, block.get("name") or "")
        elif kind == "content_block_delta":
            delta = data.get("delta") or {}
            for field in ("text", "partial_json"):
                if isinstance(delta.get(field), str):
                    return self._delta(index, data, delta, field, None if field == "text" else "")
        elif kind == "content_block_stop":
            last = self._last.get(index, {}).get("delta", {})
            return self._close(index, "delta", "text" if "text" in last else "partial_json") + [data]
        return [data]

    def _responses(self, kind: str, data: dict) -> list[dict]:
        key = (data.get("item_id"), data.get("content_index"))
        if kind == "response.output_item.added":
            item = data.get("item") or {}
            if item.get("type") not in ("message", "reasoning"):
                self._names[item.get("id")] = item.get("name") or str(item.get("type"))
        elif kind in ("response.created", "response.completed"):
            self.response_id = (data.get("response") or {}).get("id") or self.response_id
        if "reasoning" in kind:
            return [data]
        if kind.endswith(".delta") and isinstance(data.get("delta"), str):
            tool = self._names.get(data.get("item_id"), "" if "arguments" in kind else None)
            if key not in self._open:
                self._open[key] = Restorer(self.session, tool, is_json="arguments" in kind)
            return self._delta(key, data, data, "delta", tool)
        extra = self._close(key, None, "delta") if kind.endswith(".done") else []
        return extra + [restore_body(data, self.session, self._names)]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Proxy

    def do_GET(self) -> None:
        if self.path in ("/", "/health"):
            self._json(200, {"status": "ok", "providers": sorted(self.server.upstreams)})
        else:
            self._forward(b"", None)

    def do_DELETE(self) -> None:
        self._forward(b"", None)

    def do_POST(self) -> None:
        self.close_connection = True  # until the body has been read in full
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._error(411, "Safeguard needs a Content-Length header.")
        if not 0 <= length <= MAX_BODY:
            return self._error(413, "The request is larger than 64 MB.")
        raw = self.rfile.read(length)
        self.close_connection = False
        origin = urlsplit(self.headers.get("Origin", ""))
        if origin.scheme in ("http", "https") and origin.hostname not in ("localhost", "127.0.0.1", "::1"):
            return self._error(403, "Safeguard does not accept requests from websites.")
        # Requiring JSON also stops other websites from posting to this port.
        if self.headers.get_content_type() != "application/json":
            return self._error(415, "Safeguard can only check JSON, so it did not send this request on.")
        try:
            if self.headers.get("Content-Encoding", "").lower() == "gzip":
                raw = gzip.decompress(raw)
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, OSError, EOFError):
            return self._error(400, "Safeguard could not read the request as a JSON object, so it did not send it on.")

        self.server.used = True
        session = self.server.conversations.open(body)
        warnings = [
            finding
            for field in CONTENT_FIELDS
            if field not in DEVELOPER_FIELDS
            for text in _outside_text(body.get(field))
            for finding in find_injection(text)
        ]
        serious = [f for f in warnings if self.server.guard.is_blocked([f])]
        if serious and self.server.block:
            self._log("blocked", session, serious)
            return self._error(400, f"{serious[0].description}. Safeguard did not send this request on.", "safeguard_blocked")
        for field in CONTENT_FIELDS:
            if field in body:
                body[field] = session.protect(body[field])
        self._forward(json.dumps(body, ensure_ascii=False).encode(), session, serious)

    def _forward(self, body: bytes, session: Session | None, warnings: list = ()) -> None:
        name, _, rest = self.path.lstrip("/").partition("/")
        base = self.server.upstreams.get(name)
        if not base:
            known = ", ".join(f"/{key}" for key in sorted(self.server.upstreams))
            return self._error(404, f"Start the path with a provider: {known}")
        parts = urlsplit(base)
        connect = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        connection = connect(parts.netloc, timeout=TIMEOUT)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_HEADERS}
        headers["Accept-Encoding"] = "identity"
        started = False
        try:
            connection.request(self.command, f"{parts.path.rstrip('/')}/{rest}", body or None, headers)
            response = connection.getresponse()
            kind = response.headers.get_content_type()
            if session and kind == "text/event-stream":
                started = True
                self._start(response, None)
                self._relay_events(response, session)
            else:
                data = response.read()
                if session and kind == "application/json":
                    data = self._restore(data, session)
                started = True
                self._start(response, len(data))
                self.wfile.write(data)
        except (OSError, http.client.HTTPException) as problem:
            self.close_connection = True
            if not started:
                self._error(502, f"Could not reach {name}: {problem}")
        finally:
            connection.close()
        if session:
            self._log(name, session, warnings)

    def _restore(self, data: bytes, session: Session) -> bytes:
        try:
            body = json.loads(data)
        except ValueError:
            return data
        if isinstance(body, dict):
            self.server.conversations.keep(body.get("conversation"), session)
            if body.get("object") == "response":
                self.server.conversations.keep(body.get("id"), session)
        return json.dumps(restore_body(body, session), ensure_ascii=False).encode()

    def _relay_events(self, response: http.client.HTTPResponse, session: Session) -> None:
        stream = StreamRestorer(session)
        name = b""
        for line in response:
            line = line.rstrip(b"\r\n")
            if line.startswith(b"event:"):
                name = line + b"\n"
                continue
            if line.startswith(b"data:"):
                try:
                    data = json.loads(line[5:])
                except ValueError:
                    data = None
                if isinstance(data, dict):
                    for event in stream.event(data):
                        prefix = b"event: " + event["type"].encode() + b"\n" if name and "type" in event else name
                        self._chunk(prefix + b"data: " + json.dumps(event, ensure_ascii=False).encode() + b"\n\n")
                    name = b""
                    continue
            if line:
                self._chunk(name + line + b"\n\n")
                name = b""
        self.server.conversations.keep(stream.response_id, session)
        self.wfile.write(b"0\r\n\r\n")

    def _start(self, response: http.client.HTTPResponse, length: int | None) -> None:
        self.send_response(response.status)
        for key, value in response.getheaders():
            if key.lower() not in HOP_HEADERS | {"date", "server"}:
                self.send_header(key, value)
        if length is None:
            self.send_header("Transfer-Encoding", "chunked")
        else:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def _chunk(self, data: bytes) -> None:
        self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
        self.wfile.flush()

    def _error(self, status: int, message: str, kind: str = "safeguard_error") -> None:
        self._json(status, {"error": {"type": kind, "message": message}})

    def _json(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _log(self, where: str, session: Session, findings: list) -> None:
        """One line per request, with types and counts but never a value."""
        hidden = ", ".join(f"{count} {kind}" for kind, count in session.counts.items()) or "nothing"
        line = f"{where}: hid {hidden}"
        for held in dict.fromkeys(session.held):
            line += f"; kept {held.label} from {held.tool or 'a link in the answer'}"
        for finding in dict.fromkeys(f.description for f in findings):
            line += f"; warning: {finding[0].lower()}{finding[1:]}"
        print(line, file=sys.stderr, flush=True)

    def log_message(self, *args: Any) -> None:
        pass  # _log says more, without request paths


class Proxy(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # there it would let two proxies share a port

    def __init__(self, address: tuple[str, int], guard: Safeguard, upstreams: dict | None = None, block: bool = False):
        self.guard, self.block = guard, block
        self.used = False  # has any prompt been checked?
        self.upstreams = {**UPSTREAMS, **(upstreams or {})}
        for name, url in self.upstreams.items():
            if urlsplit(url).scheme not in ("http", "https"):
                raise ValueError(f"The upstream {name} needs an address that starts with http:// or https://")
        self.conversations = Conversations(guard)
        super().__init__(address, Handler)

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], OSError):  # an app hanging up is not worth a traceback
            super().handle_error(request, client_address)
