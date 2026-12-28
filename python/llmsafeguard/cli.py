"""The `safeguard` command."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
from fnmatch import fnmatch
from pathlib import Path
from typing import Iterator

from . import __version__
from .engine import SEVERITIES
from .session import Safeguard

CONFIG = "safeguard.json"
SKIP_FOLDERS = {".git", ".hg", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock", "go.sum"}
MAX_FILE = 2_000_000
IGNORE_MARK = "safeguard:ignore"
EXAMPLE_ENDINGS = ("example.com", "example.org", "example.net", ".example", ".test", ".invalid", "localhost")


def _settings(args) -> dict:
    return json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else {}


def _excluded(path: Path, patterns: list[str]) -> bool:
    """A pattern names a file or folder at any depth, or a path from here."""
    parts = path.parts
    names = [*parts, *("/".join(parts[: n + 1]) for n in range(len(parts)))]
    return any(fnmatch(name, pattern.rstrip("/")) for pattern in patterns for name in names)


def _files(paths: list[str]) -> Iterator[Path]:
    for name in paths:
        path = Path(name)
        if path.is_file():
            yield path
        elif path.is_dir():
            yield from _folder(path)
        else:
            raise SystemExit(f"safeguard: there is no file or folder called {name}")


def _folder(path: Path) -> Iterator[Path]:
    try:  # in a git repository, leave out what git ignores
        listed = subprocess.run(
            ["git", "-C", str(path), "ls-files", "-coz", "--exclude-standard"], capture_output=True, check=True
        ).stdout.decode().split("\0")
        found = [path / name for name in listed if name]
    except (OSError, subprocess.CalledProcessError):
        found = []
        for folder, folders, files in os.walk(path):
            folders[:] = [f for f in folders if f not in SKIP_FOLDERS]
            found += [Path(folder) / name for name in files]
    for file in sorted(found):
        if file.name not in SKIP_FILES and not SKIP_FOLDERS & set(file.relative_to(path).parts) and file.is_file():
            yield file


def _is_harmless(kind: str, value: str, after: str) -> bool:
    """Example addresses, and code that passes a password along, as in f(password=form.password)."""
    if kind == "EMAIL":
        return value.lower().endswith(EXAMPLE_ENDINGS)
    if kind == "PASSWORD":
        return bool(re.match(r"[A-Za-z_]\w*(?:(?:\.[A-Za-z_]\w*)+[)\],]*\Z|\(|\[)", value) or re.match(r"[A-Za-z_]+[,)]", value + after))
    return kind == "IP_ADDRESS" and value.startswith(("127.", "0.", "192.0.2.", "198.51.100.", "203.0.113.", "255."))


def _problems(guard: Safeguard, text: str, strict: bool) -> Iterator[dict]:
    lines = text.split("\n")
    line, passed = 0, 0  # `passed` is where the current line starts
    for match in guard.find(text):
        while passed + len(lines[line]) < match.start:
            passed += len(lines[line]) + 1
            line += 1
        if IGNORE_MARK in lines[line]:
            continue
        if not strict and _is_harmless(match.type, text[match.start : match.end], text[match.end : match.end + 1]):
            continue
        yield {"line": line + 1, "column": match.start - passed + 1, "type": match.type,
               "message": f"{match.type.replace('_', ' ').capitalize()} found"}
    report = guard.scan(text)
    lowest = 1 if strict else 2
    for finding in report.injection + (report.confidential if strict else []):
        if SEVERITIES.index(finding.severity) < lowest:
            continue
        where = [n for n, content in enumerate(lines, 1)
                 if finding in (r := guard.scan(content)).injection + r.confidential]
        marked = [n for n in where if IGNORE_MARK in lines[n - 1]]
        if where and len(marked) == len(where):
            continue
        yield {"line": next((n for n in where if n not in marked), 1), "column": 1,
               "type": finding.category, "message": finding.description}


def scan(args, guard: Safeguard) -> int:
    found, count = [], 0
    sources = [None] if args.paths == ["-"] else _files(args.paths)
    exclude = [*args.exclude, *_settings(args).get("exclude", [])]
    for path in sources:
        if path and _excluded(path, exclude):
            continue
        if path is None:
            name, data = "stdin", sys.stdin.buffer.read()
        else:
            name = path.as_posix()
            if path.stat().st_size > MAX_FILE:
                print(f"{name}: skipped, larger than 2 MB", file=sys.stderr)
                continue
            data = path.read_bytes()
        if b"\0" in data[:8000]:
            continue  # not a text file
        count += 1
        text = data.decode("utf-8", "replace").replace("\r\n", "\n")
        found += [{"file": name, **problem} for problem in _problems(guard, text, args.strict)]
    if args.format == "json":
        print(json.dumps(found, indent=2))
    for item in found:
        if args.format == "text":
            print(f"{item['file']}:{item['line']}:{item['column']}: {item['type']}  {item['message']}")
        elif args.format == "github":
            print(f"::error file={item['file']},line={item['line']},col={item['column']}::{item['message']}")
    if args.format != "json":
        files = "1 file" if count == 1 else f"{count} files"
        print(f"{len(found) or 'No'} problem{'' if len(found) == 1 else 's'} in {files}", file=sys.stderr)
    return 1 if found and not args.exit_zero else 0


def redact(args, guard: Safeguard) -> int:
    source = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
    session = guard.session()
    sys.stdout.buffer.write(session.protect(source.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape"))
    if args.map:
        # Readable by the current user only: it holds the real values.
        handle = os.open(args.map, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(session.export(), file)
    return 0


def restore(args, guard: Safeguard) -> int:
    source = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
    session = guard.load(json.loads(Path(args.map).read_text(encoding="utf-8")))
    sys.stdout.buffer.write(session.restore(source.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape"))
    return 0


def proxy(args, guard: Safeguard) -> int:
    from .proxy import Proxy

    server = Proxy((args.host, args.port), guard, _settings(args).get("upstreams"), args.block)
    address = f"http://{args.host}:{server.server_address[1]}"
    print(f"Safeguard is listening on {address}", file=sys.stderr)
    print(f"  OpenAI apps:    OPENAI_BASE_URL={address}/openai/v1", file=sys.stderr)
    print(f"  Anthropic apps: ANTHROPIC_BASE_URL={address}/anthropic", file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def run_app(args, guard: Safeguard) -> int:
    from .mcp import find_program
    from .proxy import Proxy

    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        raise SystemExit("safeguard: add the app's command, for example: safeguard run -- python app.py")
    program = find_program(command[0])
    if not program:
        print(f"safeguard: could not find the command {command[0]}", file=sys.stderr)
        return 127
    upstreams, env = dict(_settings(args).get("upstreams", {})), dict(os.environ)
    addresses = {}
    for variable, name, version in (("OPENAI_BASE_URL", "openai", "/v1"), ("ANTHROPIC_BASE_URL", "anthropic", "")):
        if env.get(variable):  # the app already uses another provider: keep sending its key there
            upstreams[name], version = env[variable], ""
        addresses[variable] = f"/{name}{version}"
    with Proxy(("127.0.0.1", 0), guard, upstreams, args.block) as server:
        for variable, path in addresses.items():
            env[variable] = f"http://127.0.0.1:{server.server_address[1]}{path}"
        app = subprocess.Popen([program, *command[1:]], env=env)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        while True:
            try:
                code = app.wait()
                break
            except KeyboardInterrupt:
                pass  # Ctrl-C reaches the app too, which decides when to stop
        server.shutdown()
        if not server.used:
            print("safeguard: no AI request came through, so nothing was protected. The app may set its own "
                  "address instead of reading OPENAI_BASE_URL or ANTHROPIC_BASE_URL.", file=sys.stderr)
    return code


def mcp(args, guard: Safeguard) -> int:
    from .mcp import run

    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        raise SystemExit("safeguard: add the server's command, for example: safeguard mcp -- npx some-server")
    return run(command, guard, args.block)


def _parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--config", metavar="FILE", help=f"settings file (default: {CONFIG} here, if there is one)")
    parser = argparse.ArgumentParser(
        prog="safeguard", description="Keep private data out of AI models, and out of the wrong tools."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True, metavar="command")

    def add(name, run, help):
        command = commands.add_parser(name, parents=[shared], help=help, description=help)
        command.set_defaults(run=run)
        return command

    command = add("scan", scan, "Look for secrets, personal data and injected instructions in files.")
    command.add_argument("paths", nargs="*", default=["."], help="files or folders, or - for standard input")
    command.add_argument("--format", choices=["text", "json", "github"], default="text")
    command.add_argument("--exclude", metavar="PATTERN", action="append", default=[], help="file or folder to leave out")
    command.add_argument("--strict", action="store_true", help="also report likely false alarms and weaker signs")
    command.add_argument("--exit-zero", action="store_true", help="succeed even when something is found")

    command = add("redact", redact, "Replace sensitive values in a text with labels.")
    command.add_argument("file", nargs="?", default="-")
    command.add_argument("--map", metavar="FILE", help="save the real values here, for `safeguard restore`")

    command = add("restore", restore, "Put the real values back into a text.")
    command.add_argument("file", nargs="?", default="-")
    command.add_argument("--map", metavar="FILE", required=True)

    command = add("proxy", proxy, "Run a local proxy for apps that call an AI provider.")
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=4141)
    command.add_argument("--block", action="store_true", help="refuse requests that contain injected instructions")

    command = add("run", run_app, "Run an app with its OpenAI and Anthropic requests protected.")
    command.add_argument("--block", action="store_true", help="refuse requests that contain injected instructions")
    command.add_argument("command", nargs=argparse.REMAINDER, metavar="-- command")

    command = add("mcp", mcp, "Wrap an MCP server so its results and tool calls are protected.")
    command.add_argument("--block", action="store_true", help="withhold results that contain injected instructions")
    command.add_argument("command", nargs=argparse.REMAINDER, metavar="-- command")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.config and Path(CONFIG).is_file():
        args.config = CONFIG
    try:
        guard = Safeguard.from_file(args.config) if args.config else Safeguard()
        return args.run(args, guard)
    except (OSError, ValueError, TypeError) as problem:
        print(f"safeguard: {problem}", file=sys.stderr)
        return 2
