import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { OUTCOMES, label } from "./labels";

export function Wordmark({ to = "/" }) {
  return (
    <Link to={to} className="wordmark">
      <img src="/icon.svg" alt="" width="28" height="28" />
      Safeguard
    </Link>
  );
}

/** Sanitized text, with each placeholder drawn as a strip of security tint. */
export function Redacted({ text }) {
  return text.split(/(\[[A-Z_]+_REDACTED\])/).map((piece, index) => {
    const match = piece.match(/^\[([A-Z_]+)_REDACTED\]$/);
    return match ? (
      <span key={index} className="tinted" title={piece}>
        <span>{label(match[1])}</span>
      </span>
    ) : (
      piece
    );
  });
}

const ICONS = {
  passed: <path d="M3 8.5l3.2 3.2L13 5" />,
  redacted: <path d="M2 5h12M2 8h12M2 11h12" />,
  flagged: <path d="M4 14V2.5h8l-2 3 2 3H4" />,
  blocked: <path d="M4 4l8 8M12 4l-8 8" />,
};

export function Outcome({ value }) {
  return (
    <span className={`outcome ${value}`}>
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">{ICONS[value]}</svg>
      {OUTCOMES[value].name}
    </span>
  );
}

export function Field({ label: text, hint, ...props }) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{text}</label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined} {...props} />
      {hint && <p id={`${id}-hint`} className="hint">{hint}</p>}
    </div>
  );
}

export function PasswordField(props) {
  const [shown, setShown] = useState(false);
  return (
    <div className="password">
      <Field {...props} type={shown ? "text" : "password"} />
      <button type="button" className="link" onClick={() => setShown(!shown)}>
        {shown ? "Hide" : "Show"}<span className="sr"> password</span>
      </button>
    </div>
  );
}

export function Notice({ kind = "error", children }) {
  return children ? <p className={`notice ${kind}`} role={kind === "error" ? "alert" : "status"}>{children}</p> : null;
}

export function CopyButton({ text, children = "Copy" }) {
  const [state, setState] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setState("Copied");
    } catch {
      setState("Select it and copy by hand");
    }
    setTimeout(() => setState(""), 2000);
  };
  return <button type="button" className="button small" onClick={copy} aria-live="polite">{state || children}</button>;
}

export function CodeBlock({ code }) {
  return (
    <div className="code">
      <pre tabIndex={0}><code>{code}</code></pre>
      <CopyButton text={code} />
    </div>
  );
}

/** A secret the server will never show again. */
export function OneTimeSecret({ title, value, children, onDone, done }) {
  const heading = useRef(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  return (
    <section className="one-time">
      <h2 ref={heading} tabIndex={-1}>{title}</h2>
      <p>{children}</p>
      <output className="secret">{value}</output>
      <div className="actions">
        <CopyButton text={value} />
        <button type="button" className="button primary small" onClick={onDone}>{done}</button>
      </div>
    </section>
  );
}

/** Runs an async action while tracking its busy state and error message. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = useCallback(async (action) => {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, run };
}

/**
 * Loads on mount and when the tab regains focus. Deliberately no timer:
 * polling would keep a free server and database awake all day.
 */
export function useLoad(load) {
  const [state, setState] = useState({ data: null, error: "" });
  const latest = useRef(0);
  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    try {
      const data = await load();
      if (ticket === latest.current) setState({ data, error: "" });
    } catch (problem) {
      if (ticket === latest.current) setState((old) => ({ ...old, error: problem.message }));
    }
  }, [load]);
  useEffect(() => {
    reload();
    window.addEventListener("focus", reload);
    return () => {
      latest.current++;
      window.removeEventListener("focus", reload);
    };
  }, [reload]);
  return { ...state, reload };
}

export function usePageTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} | Safeguard` : "Safeguard";
  }, [title]);
}
