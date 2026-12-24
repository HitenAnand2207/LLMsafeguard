"""Runs the shared cases. tests/cases.test.js runs the same ones in JavaScript."""

import json
import time
from pathlib import Path

import pytest

from llmsafeguard import Safeguard

CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
QUOTED = {"custom": [{"type": "CUSTOMER", "values": ['Joe "Q" Ltd']}]}
QUOTED_SOURCE = 'a@x.io password=hunter2 Joe "Q" Ltd'


def session(settings=None, source=CASES["source"]):
    result = Safeguard(**(settings or {})).session()
    result.protect(source)
    return result


@pytest.mark.parametrize("case", CASES["scan"], ids=lambda c: ascii(c["text"][:40]))
def test_scan(case):
    report = Safeguard(**case.get("settings", {})).scan(case["text"])
    assert (report.text, report.outcome) == (case["safe"], case["outcome"])
    if "categories" in case:
        assert [f.category for f in report.injection + report.confidential] == case["categories"]


@pytest.mark.parametrize("case", CASES["release"], ids=lambda c: c["name"])
def test_release(case):
    args, held = session(case.get("settings")).release(case["tool"], case["args"])
    assert args == case["expected"]
    assert [f"{h.label} {h.reason}" for h in held] == case["held"]


@pytest.mark.parametrize("answer, expected", CASES["restore"])
def test_restore_whole_and_streamed(answer, expected):
    assert session().restore(answer) == expected
    for size in (1, 3, 7):
        stream = session().stream()
        pieces = [stream.feed(answer[i : i + size]) for i in range(0, len(answer), size)]
        assert "".join(pieces) + stream.flush() == expected


@pytest.mark.parametrize("raw, expected", CASES["json_arguments"])
def test_streamed_json_arguments(raw, expected):
    for size in (1, 5, 999):
        stream = session(QUOTED, QUOTED_SOURCE).stream(tool="t", json=True)
        pieces = [stream.feed(raw[i : i + size]) for i in range(0, len(raw), size)]
        assert "".join(pieces) + stream.flush() == expected


@pytest.mark.parametrize("data, expected", CASES["protect"])
def test_protect_nested_data(data, expected):
    one = Safeguard().session()
    safe = one.protect(data)
    assert safe == expected
    assert one.protect(safe) == safe  # protecting twice changes nothing


def test_release_gives_numbers_back_as_numbers():
    one = Safeguard().session()
    safe = one.protect({"phone": 9876543210})
    assert one.release("call", safe).args == {"phone": 9876543210}
    assert one.release("call", safe, allow=[]).args == {"phone": "[PHONE_1]"}


def test_tagged_sessions_do_not_share_labels():
    one, two = Safeguard().session("a1"), Safeguard().session("7")
    assert one.protect("a@x.io") == "[EMAIL_1_a1]"
    assert two.protect("b@x.io") == "[EMAIL_1_7]"
    assert two.restore("[EMAIL_1_a1] [EMAIL_1_7]") == "[EMAIL_1_a1] b@x.io"
    assert two.release("t", "[EMAIL_1_7]", allow=["EMAIL"]).args == "b@x.io"


@pytest.mark.parametrize(
    "settings",
    [
        {"ignore": ["EMIAL"]},
        {"tools": {"send": ["EMIAL"]}},
        {"tools": {"send": "EMAIL"}},
        {"block": "always"},
        {"custom": [{"type": "lower", "pattern": "x"}]},
        {"custom": [{"type": "EMPTY"}]},
    ],
)
def test_mistyped_settings_are_refused(settings):
    with pytest.raises(ValueError):
        Safeguard(**settings)


def test_hostile_input_is_scanned_quickly():
    guard = Safeguard()
    pieces = ["1", "a.", "+91 ", "{{", "password ", "-----BEGIN PRIVATE KEY-----", "a@", "ignore all ",
              "secret", "a://b:", "a://b:c@", "a://b:c@d.io ", "api_key=", "[EMAIL_1", "A", "AB12 "]
    start = time.perf_counter()
    for piece in pieces:
        guard.scan((piece * 20_000)[:20_000])
    assert time.perf_counter() - start < 10


def test_a_saved_conversation_carries_on():
    guard = Safeguard()
    first = guard.session("k")
    first.protect("a@x.io 9876543210")
    second = guard.load(json.loads(json.dumps(first.export())))
    assert second.protect("b@x.io a@x.io") == "[EMAIL_2_k] [EMAIL_1_k]"
    assert second.restore("[PHONE_1_k]") == "9876543210"
