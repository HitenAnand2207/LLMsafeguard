import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Field, Notice, OneTimeSecret, PasswordField, Wordmark, useAction, usePageTitle } from "../ui";

function AuthPage({ title, children }) {
  usePageTitle(title);
  return (
    <div className="auth-page">
      <main className="auth">
        <Wordmark />
        {children}
      </main>
    </div>
  );
}

function useForm(initial) {
  const [values, setValues] = useState(initial);
  const bind = (name) => ({
    name,
    value: values[name],
    onChange: (event) => setValues((old) => ({ ...old, [name]: event.target.value })),
  });
  return [values, bind];
}

function RecoveryStep({ session }) {
  const { setUser } = useAuth();
  return (
    <OneTimeSecret title="Save your recovery code" value={session.recovery_code} done="I've saved it" onDone={() => setUser(session.user)}>
      This is the only way back in if you forget your password. We don't send reset emails, and we can't show this code again.
    </OneTimeSecret>
  );
}

export function LogIn() {
  const { setUser } = useAuth();
  const [values, bind] = useForm({ email: "", password: "" });
  const { busy, error, run } = useAction();
  const submit = (event) => {
    event.preventDefault();
    run(async () => setUser((await api("/api/auth/login", { method: "POST", body: values })).user));
  };
  return (
    <AuthPage title="Log in">
      <h1>Log in</h1>
      <form onSubmit={submit}>
        <Field label="Email" type="email" autoComplete="username" required autoFocus {...bind("email")} />
        <PasswordField label="Password" autoComplete="current-password" required {...bind("password")} />
        <Notice>{error}</Notice>
        <button className="button primary" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
      <p><Link to="/recover">Forgot your password?</Link></p>
      <p>New here? <Link to="/signup">Create an account</Link></p>
    </AuthPage>
  );
}

export function SignUp() {
  const { config } = useAuth();
  const [values, bind] = useForm({ email: "", password: "", signup_code: "" });
  const [session, setSession] = useState(null);
  const { busy, error, run } = useAction();
  const submit = (event) => {
    event.preventDefault();
    run(async () => setSession(await api("/api/auth/signup", { method: "POST", body: values })));
  };
  if (session) return <AuthPage title="Save your recovery code"><RecoveryStep session={session} /></AuthPage>;
  return (
    <AuthPage title="Create account">
      <h1>Create your account</h1>
      <form onSubmit={submit}>
        <Field label="Email" type="email" autoComplete="username" required autoFocus {...bind("email")} />
        <PasswordField label="Password" hint="At least 10 characters." autoComplete="new-password" minLength={10} maxLength={128} required {...bind("password")} />
        {config?.signup_code_required && (
          <Field label="Invite code" hint="This site is invite only. Ask whoever runs it for the code." autoComplete="off" required {...bind("signup_code")} />
        )}
        <Notice>{error}</Notice>
        <button className="button primary" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
      </form>
      <p>Already have an account? <Link to="/login">Log in</Link></p>
    </AuthPage>
  );
}

export function Recover() {
  const [values, bind] = useForm({ email: "", recovery_code: "", new_password: "" });
  const [session, setSession] = useState(null);
  const { busy, error, run } = useAction();
  const submit = (event) => {
    event.preventDefault();
    run(async () => setSession(await api("/api/auth/recover", { method: "POST", body: values })));
  };
  if (session) return <AuthPage title="Save your new recovery code"><RecoveryStep session={session} /></AuthPage>;
  return (
    <AuthPage title="Reset password">
      <h1>Reset your password</h1>
      <p>Use the recovery code you saved when you signed up. You'll get a new one, and every other device is logged out.</p>
      <form onSubmit={submit}>
        <Field label="Email" type="email" autoComplete="username" required autoFocus {...bind("email")} />
        <Field label="Recovery code" autoComplete="off" spellCheck={false} required {...bind("recovery_code")} />
        <PasswordField label="New password" hint="At least 10 characters." autoComplete="new-password" minLength={10} maxLength={128} required {...bind("new_password")} />
        <Notice>{error}</Notice>
        <button className="button primary" disabled={busy}>{busy ? "Resetting…" : "Reset password"}</button>
      </form>
      <p><Link to="/login">Back to log in</Link></p>
    </AuthPage>
  );
}
