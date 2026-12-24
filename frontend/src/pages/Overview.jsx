import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { OUTCOMES, label } from "../labels";
import { Notice, Outcome, useLoad, usePageTitle } from "../ui";

const NAMES = Object.keys(OUTCOMES);
const dayName = (date, options) => new Date(`${date}T12:00`).toLocaleDateString(undefined, options);

function axisTop(max) {
  const step = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find((s) => s * 4 >= max) || Math.ceil(max / 4);
  return Math.max(1, Math.ceil(max / step)) * step;
}

function DailyChart({ days }) {
  const [active, setActive] = useState(null);
  const top = axisTop(Math.max(...days.map((d) => NAMES.reduce((sum, n) => sum + d[n], 0)), 1));
  const shown = active === null ? null : days[active];
  return (
    <figure className="chart">
      <figcaption>
        <h2>Requests per day</h2>
        <ul className="legend">
          {NAMES.map((n) => <li key={n}><i className={`fill ${n}`} />{OUTCOMES[n].name}</li>)}
        </ul>
      </figcaption>
      <div className="plot" onMouseLeave={() => setActive(null)}>
        <span className="tick max">{top}</span>
        <span className="tick zero">0</span>
        {days.map((day, index) => (
          <button
            key={day.date}
            type="button"
            className="day"
            onMouseEnter={() => setActive(index)}
            onFocus={() => setActive(index)}
            onBlur={() => setActive(null)}
            aria-label={`${dayName(day.date, { day: "numeric", month: "long" })}: ${NAMES.map((n) => `${day[n]} ${n}`).join(", ")}`}
          >
            <span className="stack">
              {[...NAMES].reverse().map((n) => day[n] > 0 && <i key={n} className={`fill ${n}`} style={{ height: `${(day[n] / top) * 100}%` }} />)}
            </span>
            <span className="date">{(days.length - 1 - index) % 3 === 0 ? dayName(day.date, { day: "numeric", month: "short" }) : ""}</span>
          </button>
        ))}
        {shown && (
          <div className="tip" style={{ left: `${((active + 0.5) / days.length) * 100}%` }} data-edge={active < 3 ? "left" : active > days.length - 4 ? "right" : ""}>
            <strong>{dayName(shown.date, { weekday: "short", day: "numeric", month: "short" })}</strong>
            {NAMES.map((n) => <span key={n}><i className={`fill ${n}`} />{OUTCOMES[n].name}<b>{shown[n]}</b></span>)}
          </div>
        )}
      </div>
      <details>
        <summary>Show as a table</summary>
        <div className="scroll"><table>
          <thead><tr><th>Day</th>{NAMES.map((n) => <th key={n} className="num">{OUTCOMES[n].name}</th>)}</tr></thead>
          <tbody>{[...days].reverse().map((d) => (
            <tr key={d.date}><td>{dayName(d.date, { day: "numeric", month: "short" })}</td>{NAMES.map((n) => <td key={n} className="num">{d[n]}</td>)}</tr>
          ))}</tbody>
        </table></div>
      </details>
    </figure>
  );
}

function FirstSteps() {
  const { user, config } = useAuth();
  const shared = config?.shared_key_daily_limit > 0;
  return (
    <section className="sheet">
      <h2>Get your first request through</h2>
      <ol className="steps">
        <li>
          <Link to="/app/settings">{user.has_provider_key ? "Your Groq key is saved" : "Save your Groq key"}</Link>
          <p>{shared && !user.has_provider_key ? `Optional. Without one you share this site's key, up to ${config.shared_key_daily_limit} requests a day.` : "Safeguard uses it to pass your covered prompts to the model."}</p>
        </li>
        <li><Link to="/app/keys">Create an API key</Link><p>Your app uses it to identify itself to Safeguard.</p></li>
        <li><Link to="/app/connect">Change two lines in your app</Link><p>Any OpenAI-compatible client works.</p></li>
      </ol>
      <p>Just looking? <Link to="/app/test">Test a prompt</Link> without connecting anything.</p>
    </section>
  );
}

export default function Overview() {
  usePageTitle("Overview");
  const load = useCallback(() => api(`/api/stats?days=14&utc_offset=${-new Date().getTimezoneOffset()}`), []);
  const { data, error, reload } = useLoad(load);
  const { total = 0, outcomes = {} } = data || {};
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Overview</h1>
          <p>The last 14 days, including prompts you tested by hand.</p>
        </div>
        <button type="button" className="button" onClick={reload}>Refresh</button>
      </div>
      <Notice>{error}</Notice>
      {!data && !error && <p className="loading" role="status">Loading your numbers…</p>}
      {data && total === 0 && <FirstSteps />}
      {data && total > 0 && (
        <>
          <section className="tally" aria-label="Results">
            <p className="total"><strong>{total.toLocaleString()}</strong> {total === 1 ? "request" : "requests"} checked</p>
            <ul>
              {NAMES.map((n) => (
                <li key={n}>
                  <Link to={`/app/requests?outcome=${n}`}>
                    <Outcome value={n} />
                    <strong>{outcomes[n].toLocaleString()}</strong>
                    <span>{OUTCOMES[n].meaning}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
          <DailyChart days={data.days} />
          <section className="found">
            <h2>What was found</h2>
            {data.findings.length === 0 ? <p>Nothing sensitive so far.</p> : (
              <table>
                <thead><tr><th>Finding</th><th className="num">Requests</th></tr></thead>
                <tbody>
                  {data.findings.map((f) => (
                    <tr key={f.kind + f.type}><td>{label(f.type)}</td><td className="num">{f.requests}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </>
  );
}
