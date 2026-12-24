import { useEffect } from "react";
import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import { Notice, Wordmark, useAction, usePageTitle } from "./ui";
import Landing from "./pages/Landing";
import { LogIn, Recover, SignUp } from "./pages/Auth";
import Overview from "./pages/Overview";
import Requests from "./pages/Requests";
import TestPrompt from "./pages/TestPrompt";
import Keys from "./pages/Keys";
import Connect from "./pages/Connect";
import Settings from "./pages/Settings";

const NAV = [
  ["/app", "Overview"],
  ["/app/requests", "Requests"],
  ["/app/test", "Test a prompt"],
  ["/app/keys", "API keys"],
  ["/app/connect", "Connect an app"],
  ["/app/settings", "Settings"],
];

function Shell() {
  const { user, logOut } = useAuth();
  const { error, run } = useAction();
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0); // braces matter: newer browsers return a promise here
  }, [pathname]);

  if (user === undefined) return <p className="loading" role="status">Opening your account…</p>;
  if (user === null) return <Navigate to="/login" replace state={{ from: pathname }} />;
  return (
    <div className="shell">
      <a className="skip" href="#main">Skip to content</a>
      <header className="side">
        <Wordmark to="/app" />
        <nav aria-label="Main">
          {NAV.map(([to, name]) => (
            <NavLink key={to} to={to} end={to === "/app"}>{name}</NavLink>
          ))}
        </nav>
        <div className="who">
          <span title={user.email}>{user.email}</span>
          <button type="button" className="link" onClick={() => run(logOut)}>Log out</button>
          <Notice>{error}</Notice>
        </div>
      </header>
      <main id="main"><Outlet /></main>
    </div>
  );
}

function SignedOutOnly() {
  const { user } = useAuth();
  const { state } = useLocation();
  return user ? <Navigate to={state?.from || "/app"} replace /> : <Outlet />;
}

function NotFound() {
  usePageTitle("Page not found");
  return (
    <main className="auth">
      <Wordmark />
      <h1>Page not found</h1>
      <p>The address may be mistyped. <Link to="/">Go to the home page</Link></p>
    </main>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route element={<SignedOutOnly />}>
        <Route path="/login" element={<LogIn />} />
        <Route path="/signup" element={<SignUp />} />
        <Route path="/recover" element={<Recover />} />
      </Route>
      <Route path="/app" element={<Shell />}>
        <Route index element={<Overview />} />
        <Route path="requests" element={<Requests />} />
        <Route path="test" element={<TestPrompt />} />
        <Route path="keys" element={<Keys />} />
        <Route path="connect" element={<Connect />} />
        <Route path="settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
