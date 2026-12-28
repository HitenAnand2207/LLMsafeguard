// Runs the shared cases. tests/test_cases.py runs the same ones in Python.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Safeguard } from "llmsafeguard";

const cases = JSON.parse(readFileSync(new URL("cases.json", import.meta.url), "utf8"));
const quoted = { custom: [{ type: "CUSTOMER", values: ['Joe "Q" Ltd'] }] };

function session(settings, source = cases.source) {
  const result = new Safeguard(settings).session();
  result.protect(source);
  return result;
}

function streamed(stream, text, size) {
  let out = "";
  for (let i = 0; i < text.length; i += size) out += stream.feed(text.slice(i, i + size));
  return out + stream.flush();
}

for (const item of cases.scan) {
  test(`scan: ${item.text.slice(0, 40)}`, () => {
    const report = new Safeguard(item.settings).scan(item.text);
    assert.deepEqual([report.text, report.outcome], [item.safe, item.outcome]);
    if (item.categories) {
      assert.deepEqual([...report.injection, ...report.confidential].map((f) => f.category), item.categories);
    }
  });
}

for (const item of cases.release) {
  test(`release: ${item.name}`, () => {
    const { args, held } = session(item.settings).release(item.tool, item.args);
    assert.deepEqual(args, item.expected);
    assert.deepEqual(held.map((h) => `${h.label} ${h.reason}`), item.held);
  });
}

for (const [answer, expected] of cases.restore) {
  test(`restore: ${answer.slice(0, 40)}`, () => {
    assert.equal(session().restore(answer), expected);
    for (const size of [1, 3, 7]) assert.equal(streamed(session().stream(), answer, size), expected);
  });
}

for (const [raw, expected] of cases.json_arguments) {
  test(`json arguments: ${raw}`, () => {
    for (const size of [1, 5, 999]) {
      const one = session(quoted, 'a@x.io password=hunter2 Joe "Q" Ltd');
      assert.equal(streamed(one.stream({ tool: "t", json: true }), raw, size), expected);
    }
  });
}

for (const [data, expected] of cases.protect) {
  test(`protect: ${JSON.stringify(data).slice(0, 50)}`, () => {
    const one = new Safeguard().session();
    const safe = one.protect(data);
    assert.deepEqual(safe, expected);
    assert.deepEqual(one.protect(safe), safe);
  });
}

test("release gives numbers back as numbers", () => {
  const one = new Safeguard().session();
  const safe = one.protect({ phone: 9876543210 });
  assert.deepEqual(one.release("call", safe).args, { phone: 9876543210 });
  assert.deepEqual(one.release("call", safe, { allow: [] }).args, { phone: "[PHONE_1]" });
});

test("mistyped settings are refused", () => {
  for (const settings of [
    { ignore: ["EMIAL"] },
    { tools: { send: ["EMIAL"] } },
    { tools: { send: "EMAIL" } },
    { block: "always" },
    { custom: [{ type: "lower", pattern: "x" }] },
    { custom: [{ type: "EMPTY" }] },
  ]) {
    assert.throws(() => new Safeguard(settings));
  }
});

test("a saved conversation carries on", () => {
  const guard = new Safeguard();
  const first = guard.session("k");
  first.protect("a@x.io 9876543210");
  const second = guard.load(JSON.parse(JSON.stringify(first.export())));
  assert.equal(second.protect("b@x.io a@x.io"), "[EMAIL_2_k] [EMAIL_1_k]");
  assert.equal(second.restore("[PHONE_1_k]"), "9876543210");
});

test("a saved chat keeps its labels when the text and settings change", () => {
  const first = new Safeguard().session();
  first.protect("mail a@x.io");
  const next = new Safeguard({ custom: [{ type: "NAME", values: ["Rahul"] }] }).load(first.export());
  assert.equal(next.protect("Rahul: b@x.io, a@x.io"), "[NAME_1]: [EMAIL_2], [EMAIL_1]");
  assert.equal(next.restore("[EMAIL_1] [NAME_1]"), "a@x.io Rahul");
});
