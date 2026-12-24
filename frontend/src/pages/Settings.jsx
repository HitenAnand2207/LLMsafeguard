import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Field, Notice, OneTimeSecret, PasswordField, useAction, usePageTitle } from "../ui";

function Section({ title, about, children }) {
  return (
    <section className="setting">
      <div><h2>{title}</h2><p>{about}</p></div>
      <div>{children}</div>
    </section>
  );
}

function ProviderKey() {
  const { user, config, updateUser } = useAuth();
  const [key, setKey] = useState("");
  const { busy, error, run } = useAction();
  const save = (event) => {
    event.preventDefault();
    run(async () => {
      await api("/api/account/provider-key", { method: "PUT", body: { key: key.trim() } });
      setKey("");
      updateUser({ has_provider_key: true });
    });
  };
  const shared = config?.shared_key_daily_limit;
  return (
    <Section title="Groq key" about={<>Used to pass your covered prompts to the model. It is encrypted before it is stored. <a href="https://console.groq.com/keys" target="_blank" rel="noreferrer">Get a free key from Groq</a></>}>
      {user.has_provider_key ? (
        <div className="actions spread">
          <p>A key is saved.</p>
          <button type="button" className="button" disabled={busy} onClick={() => run(async () => {
            await api("/api/account/provider-key", { method: "DELETE" });
            updateUser({ has_provider_key: false });
          })}>Remove key</button>
        </div>
      ) : (
        <form onSubmit={save}>
          <Field label="Groq API key" type="password" autoComplete="off" placeholder="gsk_…" required value={key} onChange={(e) => setKey(e.target.value)}
            hint={shared ? `Without your own, you can use this site's key for ${shared} requests a day.` : undefined} />
          <button className="button primary" disabled={busy}>Save key</button>
        </form>
      )}
      <Notice>{error}</Notice>
    </Section>
  );
}

function Policy() {
  const { user, setUser } = useAuth();
  const { busy, error, run } = useAction();
  const save = (changes) => run(async () => {
    const body = { block_level: user.block_level, block_confidential: user.block_confidential, ...changes };
    setUser((await api("/api/account/policy", { method: "PUT", body })).user);
  });
  const levels = [
    ["balanced", "Balanced", "Blocks clear attacks. Flags things that are often innocent, like code with eval()."],
    ["strict", "Strict", "Blocks everything suspicious. Expect some ordinary prompts to be stopped."],
  ];
  return (
    <Section title="Blocking" about="Private data is always covered. This decides what gets stopped completely.">
      <fieldset disabled={busy}>
        <legend className="sr">Blocking level</legend>
        {levels.map(([value, name, about]) => (
          <label key={value} className="choice">
            <input type="radio" name="level" checked={user.block_level === value} onChange={() => save({ block_level: value })} />
            <span><strong>{name}</strong>{about}</span>
          </label>
        ))}
        <label className="choice">
          <input type="checkbox" checked={user.block_confidential} onChange={(e) => save({ block_confidential: e.target.checked })} />
          <span><strong>Block confidential business content</strong>NDA material, insider financials, merger plans and similar. Otherwise it is only flagged.</span>
        </label>
      </fieldset>
      <Notice>{error}</Notice>
    </Section>
  );
}

function ChangePassword() {
  const [values, setValues] = useState({ current_password: "", new_password: "" });
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useAction();
  const bind = (name) => ({ value: values[name], onChange: (e) => { setSaved(false); setValues((old) => ({ ...old, [name]: e.target.value })); } });
  return (
    <Section title="Password" about="Changing it logs out every other device.">
      <form onSubmit={(event) => {
        event.preventDefault();
        run(async () => {
          await api("/api/account/password", { method: "POST", body: values });
          setValues({ current_password: "", new_password: "" });
          setSaved(true);
        });
      }}>
        <PasswordField label="Current password" autoComplete="current-password" required {...bind("current_password")} />
        <PasswordField label="New password" hint="At least 10 characters." autoComplete="new-password" minLength={10} maxLength={128} required {...bind("new_password")} />
        <button className="button primary" disabled={busy}>Change password</button>
      </form>
      <Notice>{error}</Notice>
      <Notice kind="good">{saved && "Password changed."}</Notice>
    </Section>
  );
}

function PasswordGate({ button, danger, onConfirm }) {
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  return (
    <form onSubmit={(event) => {
      event.preventDefault();
      run(async () => {
        await onConfirm(password);
        setPassword("");
      });
    }}>
      <PasswordField label="Current password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      <Notice>{error}</Notice>
      <button className={`button ${danger ? "danger" : ""}`} disabled={busy}>{button}</button>
    </form>
  );
}

export default function Settings() {
  usePageTitle("Settings");
  const { setUser } = useAuth();
  const [code, setCode] = useState("");
  const { busy, error, run } = useAction();
  return (
    <>
      <div className="page-head"><h1>Settings</h1></div>
      <ProviderKey />
      <Policy />
      <ChangePassword />
      <Section title="Recovery code" about="The only way to reset a forgotten password. Making a new one cancels the old one.">
        {code ? (
          <OneTimeSecret title="Your new recovery code" value={code} done="I've saved it" onDone={() => setCode("")}>We can't show it again.</OneTimeSecret>
        ) : (
          <PasswordGate button="Make a new code" onConfirm={async (password) => setCode((await api("/api/account/recovery-code", { method: "POST", body: { password } })).recovery_code)} />
        )}
      </Section>
      <Section title="Devices" about="Use this if you logged in on a computer you no longer trust. API keys keep working.">
        <button type="button" className="button" disabled={busy} onClick={() => run(async () => {
          await api("/api/account/logout-everywhere", { method: "POST" });
          setUser(null);
        })}>Log out everywhere</button>
        <Notice>{error}</Notice>
      </Section>
      <Section title="Delete account" about="Removes your account, history, API keys and saved Groq key for good. Connected apps stop working.">
        <PasswordGate button="Delete account" danger onConfirm={async (password) => {
          await api("/api/account/delete", { method: "POST", body: { password } });
          setUser(null);
        }} />
      </Section>
    </>
  );
}
