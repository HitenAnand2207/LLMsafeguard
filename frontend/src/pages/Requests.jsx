import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { OUTCOMES, fullDate, label, when } from "../labels";
import { Notice, Outcome, Redacted, useAction, useLoad, usePageTitle } from "../ui";

const KINDS = { redaction: "Covered", injection: "Attack pattern", confidential: "Confidential" };
const STATUS = {
  success: "Answered by the model",
  pending: "Sent, no answer recorded",
  error: "The model returned an error",
  blocked: "Never sent to the model",
  inspect: "Test only, not sent",
};

export function Findings({ items }) {
  if (!items.length) return <p>Nothing sensitive was recognised.</p>;
  return (
    <ul className="findings">
      {items.map((f) => (
        <li key={f.kind + f.type}><strong>{label(f.type)}</strong><span>{f.description || KINDS[f.kind]}</span></li>
      ))}
    </ul>
  );
}

function Row({ request }) {
  return (
    <details className="request" name="request">
      <summary>
        <Outcome value={request.outcome} />
        <span className="excerpt">{request.status === "error" && <em>Model error. </em>}<Redacted text={request.text.slice(0, 200) || "No user message"} /></span>
        <time dateTime={new Date(request.created_at * 1000).toISOString()} title={fullDate(request.created_at)}>{when(request.created_at)}</time>
      </summary>
      <div className="request-body">
        <p className="prose"><Redacted text={request.text || "This request had no user message."} /></p>
        <div>
          <Findings items={request.findings} />
          <dl className="meta">
            <div><dt>Result</dt><dd>{STATUS[request.status]}</dd></div>
            {request.error && <div><dt>Error</dt><dd>{request.error}</dd></div>}
            {request.model && <div><dt>Model</dt><dd>{request.model}</dd></div>}
            <div><dt>Time</dt><dd>{fullDate(request.created_at)}</dd></div>
          </dl>
        </div>
      </div>
    </details>
  );
}

export default function Requests() {
  usePageTitle("Requests");
  const { config } = useAuth();
  const [params, setParams] = useSearchParams();
  const outcome = params.get("outcome") in OUTCOMES ? params.get("outcome") : "";
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  const [older, setOlder] = useState([]);
  const [confirming, setConfirming] = useState(false);
  const more = useAction();
  const clearing = useAction();

  useEffect(() => {
    const timer = setTimeout(() => setQuery(typed.trim()), 300);
    return () => clearTimeout(timer);
  }, [typed]);

  const fetchPage = useCallback((before) => {
    const search = new URLSearchParams();
    if (outcome) search.set("outcome", outcome);
    if (query) search.set("q", query);
    if (before) search.set("before", before);
    return api(`/api/requests?${search}`);
  }, [outcome, query]);
  const loadFirst = useCallback(async () => {
    const page = await fetchPage();
    setOlder([]);
    return page;
  }, [fetchPage]);
  const { data, error, reload } = useLoad(loadFirst);

  const pages = data ? [data, ...older] : [];
  const rows = pages.flatMap((page) => page.requests);
  const hasMore = pages.at(-1)?.has_more;
  const filtered = Boolean(outcome || query);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Requests</h1>
          <p>Newest first, with private data already covered.{config ? ` The latest ${config.history_limit.toLocaleString()} are kept.` : ""}</p>
        </div>
        <button type="button" className="button" onClick={reload}>Refresh</button>
      </div>
      <div className="filters">
        <input type="search" aria-label="Search prompt text" placeholder="Search prompt text" value={typed} onChange={(e) => setTyped(e.target.value)} />
        <select aria-label="Result" value={outcome} onChange={(e) => setParams(e.target.value ? { outcome: e.target.value } : {})}>
          <option value="">All results</option>
          {Object.entries(OUTCOMES).map(([key, { name }]) => <option key={key} value={key}>{name}</option>)}
        </select>
      </div>
      <Notice>{error || more.error || clearing.error}</Notice>
      {!data && !error && <p className="loading" role="status">Loading requests…</p>}
      {data && rows.length === 0 && (
        <div className="empty">
          <h2>{filtered ? "Nothing matches" : "No requests yet"}</h2>
          <p>{filtered ? "Try a different word or result." : <>Requests show up here once you <Link to="/app/connect">connect an app</Link> or <Link to="/app/test">test a prompt</Link>.</>}</p>
        </div>
      )}
      <div className="requests">{rows.map((r) => <Row key={r.id} request={r} />)}</div>
      {rows.length > 0 && (
        <div className="actions spread">
          {hasMore ? (
            <button type="button" className="button" disabled={more.busy} onClick={() => more.run(async () => {
              const page = await fetchPage(rows.at(-1).id);
              setOlder((old) => [...old, page]);
            })}>{more.busy ? "Loading…" : "Load older"}</button>
          ) : <span />}
          {confirming ? (
            <span className="actions">
              Delete your whole history for good?
              <button type="button" className="button danger" disabled={clearing.busy} onClick={() => clearing.run(async () => {
                await api("/api/requests", { method: "DELETE" });
                setConfirming(false);
                await reload();
              })}>Delete history</button>
              <button type="button" className="button" onClick={() => setConfirming(false)}>Keep it</button>
            </span>
          ) : <button type="button" className="link" onClick={() => setConfirming(true)}>Delete history</button>}
        </div>
      )}
    </>
  );
}
