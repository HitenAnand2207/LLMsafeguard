"""Wraps an MCP server: `safeguard mcp -- npx some-server`.

What the server returns is protected before the model sees it. When the model
calls a tool, labels are filled in only as far as that tool is allowed.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
from typing import IO, Any, Iterator

from .engine import find_injection
from .session import Safeguard, Session

RESULTS = {"tools/call", "resources/read", "prompts/get"}


def _texts(node: Any) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, (list, dict)):
        for item in node.values() if isinstance(node, dict) else node:
            yield from _texts(item)


class Wrapper:
    def __init__(self, guard: Safeguard, block: bool = False, log: IO = sys.stderr):
        self.guard, self.block, self.log = guard, block, log
        # Each wrapped server has its own tag, so [EMAIL_1] from one can never be
        # filled in with an address from another.
        self.session: Session = guard.session(secrets.token_hex(2))
        self._waiting: dict[Any, str] = {}
        self._lock = threading.Lock()

    def _warn(self, message: str) -> None:
        print(f"safeguard: {message}", file=self.log, flush=True)

    def from_client(self, message: Any) -> Any:
        if isinstance(message, list):
            return [self.from_client(item) for item in message]
        if not isinstance(message, dict):
            return message
        with self._lock:
            method = message.get("method")
            if method and "id" in message:
                self._waiting[message["id"]] = method
            if method == "tools/call" and isinstance(message.get("params"), dict):
                params = message["params"]
                tool = str(params.get("name", ""))
                args, held = self.session.release(tool, params.get("arguments"))
                for item in held:
                    self._warn(f"kept {item.label} from {tool}")
                if "arguments" in params:
                    return {**message, "params": {**params, "arguments": args}}
            elif "result" in message:  # an answer to something the server asked
                return {**message, "result": self.session.restore(message["result"])}
        return message

    def from_server(self, message: Any) -> Any:
        if isinstance(message, list):
            return [self.from_server(item) for item in message]
        if not isinstance(message, dict):
            return message
        with self._lock:
            if "method" in message:
                return {**message, "params": self.session.protect(message["params"])} if "params" in message else message
            method = self._waiting.pop(message.get("id"), None)
            if "error" in message:
                return {**message, "error": self.session.protect(message["error"])}
            result = message.get("result")
            findings = [f for text in _texts(result) for f in find_injection(text)]
            serious = [f for f in findings if self.guard.is_blocked([f])]
            for text in dict.fromkeys(f.description for f in serious):
                self._warn(f"{method or 'a result'}: {text[0].lower()}{text[1:]}")
            if method not in RESULTS:
                return message
            if serious and self.block and method == "tools/call":
                text = f"Safeguard withheld this result. {serious[0].description}."
                return {**message, "result": {"content": [{"type": "text", "text": text}], "isError": True}}
            return {**message, "result": self.session.protect(result)}


def _relay(source: IO[bytes], target: IO[bytes], change) -> None:
    for line in source:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            continue  # not part of the protocol, and it cannot be checked
        target.write(json.dumps(change(message), ensure_ascii=False).encode() + b"\n")
        target.flush()


def find_program(name: str) -> str | None:
    """The full path of a command. Windows cannot start `.venv/Scripts/python` as written."""
    found = shutil.which(name) or shutil.which(name + ".exe")
    return os.path.abspath(found) if found else None


def run(command: list[str], guard: Safeguard, block: bool = False) -> int:
    program = find_program(command[0])
    if not program:
        print(f"safeguard: could not find the command {command[0]}", file=sys.stderr)
        return 127
    server = subprocess.Popen([program, *command[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    wrapper = Wrapper(guard, block)

    def from_client() -> None:
        try:
            _relay(sys.stdin.buffer, server.stdin, wrapper.from_client)
            server.stdin.close()
        except OSError:
            pass  # the server has gone; the main thread is about to finish

    threading.Thread(target=from_client, daemon=True).start()
    try:
        _relay(server.stdout, sys.stdout.buffer, wrapper.from_server)
        return server.wait()
    except (KeyboardInterrupt, OSError):
        server.terminate()
        return 1
