import { CircleCheck, CircleX, KeyRound, Lock } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import Logo from "../../components/Logo.jsx";
import PasswordChecklist from "../../components/PasswordChecklist.jsx";
import { ErrorBanner, TextField } from "../../components/ui.jsx";
import { api } from "../../api/client.js";
import { passwordChecks } from "../../passwordPolicy.js";

/** Opened from the emailed link: choose a new password (the link works once, for 30 minutes).
 * Customers and staff share this page; `staff` only changes where the links lead. */
export default function ResetPassword({ staff = false }) {
  const signIn = staff ? "/staff/signin" : "/signin";
  const forgot = staff ? "/agent/forgot-password" : "/forgot-password";
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  // checking | ready | invalid | done (a link without a token is invalid straight away)
  const [state, setState] = useState(token ? "checking" : "invalid");
  const [message, setMessage] = useState(
    token ? "" : "This reset link is incomplete. Please request a new one.",
  );
  const [form, setForm] = useState({ password: "", confirm: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    api("/auth/reset-password/check", { method: "POST", body: { token } })
      .then(() => setState("ready"))
      .catch((err) => {
        setState("invalid");
        setMessage(err.message);
      });
  }, [token]);

  const mismatch = form.confirm.length > 0 && form.password !== form.confirm;
  const strong = passwordChecks(form.password).every((c) => c.ok);

  async function handleSubmit(event) {
    event.preventDefault();
    if (mismatch || !strong) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api("/auth/reset-password", {
        method: "POST",
        body: { token, password: form.password },
      });
      setMessage(result.message);
      setState("done");
    } catch (err) {
      if (err.status === 400 && /invalid or has expired/i.test(err.message)) {
        setMessage(err.message);
        setState("invalid");
      } else {
        setError(err); // e.g. a password the server's rules refuse
      }
    } finally {
      setBusy(false);
    }
  }

  const heading = {
    checking: ["Checking your link…", KeyRound],
    ready: ["Choose a new password", KeyRound],
    invalid: ["This link can't be used", CircleX],
    done: ["Password changed", CircleCheck],
  }[state];
  const Icon = heading[1];

  return (
    <div className="auth-page">
      <div className="auth-heading">
        <div className="brand brand-lg">
          <Logo size={40} /> Vaultify
        </div>
        <div className="agent-signin-art" aria-hidden="true">
          <Icon size={52} />
        </div>
        <h1>{heading[0]}</h1>
      </div>

      {state === "ready" && (
        <form className="card auth-card" onSubmit={handleSubmit}>
          <ErrorBanner error={error} />
          <TextField label="New Password" icon={Lock} type="password" required minLength={8}
            maxLength={72} autoComplete="new-password" value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <PasswordChecklist password={form.password} fullName="" email="" />
          <TextField label="Confirm New Password" icon={Lock} type="password" required
            autoComplete="new-password" value={form.confirm}
            onChange={(e) => setForm({ ...form, confirm: e.target.value })}
            hint={mismatch ? "The passwords do not match." : undefined} />
          <button className="btn btn-primary btn-block" disabled={busy || mismatch || !strong}>
            {busy ? "Saving…" : "Set new password"}
          </button>
        </form>
      )}

      {(state === "invalid" || state === "done") && (
        <div className="card auth-card">
          <div className={state === "done" ? "notice" : "error-banner"}>{message}</div>
          {state === "done" ? (
            <Link className="btn btn-primary btn-block" to={signIn}>Sign In</Link>
          ) : (
            <Link className="btn btn-primary btn-block" to={forgot}>
              Request a new link
            </Link>
          )}
        </div>
      )}
    </div>
  );
}