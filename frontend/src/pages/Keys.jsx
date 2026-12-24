import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { fullDate, when } from "../labels";
import { Field, Notice, OneTimeSecret, useAction, useLoad, usePageTitle } from "../ui";

export default function Keys() {
  usePageTitle("API keys");
  const load = useCallback(() => api("/api/keys"), []);
  const { data, error, reload } = useLoad(load);
  const [name, setName] = useState("");
  const [created, setCreated] = useState(null);
  const [confirming, setConfirming] = useState(null);
  const action = useAction();

  const create = (event) => {
    event.preventDefault();
    action.run(async () => {
      setCreated(await api("/api/keys", { method: "POST", body: { name } }));
      setName("");
      await reload();
    });
  };
  const revoke = (id) => action.run(async () => {
    await api(`/api/keys/${id}`, { method: "DELETE" });
    setConfirming(null);
    await reload();
  });

  return (
    <>
      <div className="page-head">
        <div>
          <h1>API keys</h1>
          <p>Give each app its own key, so you can cut one off without breaking the rest.</p>
        </div>
      </div>
      {created ? (
        <OneTimeSecret title={`Copy the key for ${created.key.name}`} value={created.secret} done="I've saved it" onDone={() => setCreated(null)}>
          We only store a fingerprint of it, so this is the one time you can see it.
        </OneTimeSecret>
      ) : (
        <form className="inline-form" onSubmit={create}>
          <Field label="App name" placeholder="Support bot" maxLength={60} required value={name} onChange={(e) => setName(e.target.value)} />
          <button className="button primary" disabled={action.busy}>Create key</button>
        </form>
      )}
      <Notice>{error || action.error}</Notice>
      {!data && !error && <p className="loading" role="status">Loading keys…</p>}
      {data?.keys.length === 0 && <div className="empty"><h2>No keys yet</h2><p>Create one above, then follow <Link to="/app/connect">Connect an app</Link>.</p></div>}
      {data?.keys.length > 0 && (
        <div className="scroll"><table>
          <thead><tr><th>App</th><th>Key starts with</th><th>Created</th><th>Last used</th><th><span className="sr">Actions</span></th></tr></thead>
          <tbody>
            {data.keys.map((key) => (
              <tr key={key.id}>
                <td>{key.name}</td>
                <td><code>{key.prefix}…</code></td>
                <td title={fullDate(key.created_at)}>{when(key.created_at)}</td>
                <td>{key.last_used_at ? when(key.last_used_at) : "Never"}</td>
                <td className="num">
                  {confirming === key.id ? (
                    <span className="actions">
                      <button type="button" className="button danger small" disabled={action.busy} onClick={() => revoke(key.id)}>Revoke {key.name}</button>
                      <button type="button" className="button small" onClick={() => setConfirming(null)}>Keep</button>
                    </span>
                  ) : <button type="button" className="link" onClick={() => setConfirming(key.id)}>Revoke<span className="sr"> {key.name}</span></button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </>
  );
}
