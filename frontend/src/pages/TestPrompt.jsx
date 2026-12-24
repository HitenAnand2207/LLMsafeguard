import { useState } from "react";
import { api } from "../api";
import { OUTCOMES } from "../labels";
import { CopyButton, Notice, Outcome, Redacted, useAction, usePageTitle } from "../ui";
import { Findings } from "./Requests";

export default function TestPrompt() {
  usePageTitle("Test a prompt");
  const [prompt, setPrompt] = useState("");
  const [result, setResult] = useState(null);
  const { busy, error, run } = useAction();
  const submit = (event) => {
    event.preventDefault();
    run(async () => setResult(await api("/guard/inspect", { method: "POST", body: { prompt } })));
  };
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Test a prompt</h1>
          <p>Checks a prompt against your blocking rules. It is not sent to a model.</p>
        </div>
      </div>
      <form className="test" onSubmit={submit}>
        <label htmlFor="prompt">Prompt</label>
        <textarea id="prompt" rows={7} maxLength={20000} required value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Paste a prompt your app might send" />
        <Notice>{error}</Notice>
        <button className="button primary" disabled={busy || !prompt.trim()}>{busy ? "Checking…" : "Check prompt"}</button>
      </form>
      {result && (
        <section className="sheet" aria-live="polite">
          <div className="side-head">
            <h2>{OUTCOMES[result.outcome].meaning}</h2>
            <Outcome value={result.outcome} />
          </div>
          <p className="prose"><Redacted text={result.sanitized} /></p>
          <Findings items={result.findings} />
          <CopyButton text={result.sanitized}>Copy covered text</CopyButton>
        </section>
      )}
    </>
  );
}
