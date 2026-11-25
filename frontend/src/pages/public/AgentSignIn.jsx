import { Headset, Lock, Mail } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import InvalidEmailDialog from "../../components/InvalidEmailDialog.jsx";
import Logo from "../../components/Logo.jsx";
import { ErrorBanner, TextField } from "../../components/ui.jsx";
import { useAuth } from "../../auth/AuthContext.jsx";
import { isAllowedEmail, isDomainError } from "../../constants.js";

/** Support Agent Portal sign-in. Customer accounts cannot sign in here. */
export default function AgentSignIn() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "", remember: false });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [invalidEmail, setInvalidEmail] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    // Read what is really in the boxes: browser autofill can show a saved email without
    // telling React, which would otherwise leave the email empty.
    const fields = new FormData(event.currentTarget);
    const email = String(fields.get("email") || "").trim();
    const password = String(fields.get("password") || "");
    setForm((current) => ({ ...current, email, password }));

    if (!isAllowedEmail(email)) {
      setInvalidEmail(true); // checked again by the API
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await signIn("agent", email, password, form.remember);
      navigate(location.state?.from || "/agent", { replace: true });
    } catch (err) {
      if (isDomainError(err)) setInvalidEmail(true);
      else setError(err);
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-heading">
        <div className="brand brand-lg">
          <Logo size={40} /> Vaultify
        </div>
        <span className="hero-tag">Support Agent Portal</span>
        <div className="agent-signin-art" aria-hidden="true">
          <Headset size={56} />
        </div>
        <h1>Agent Sign In</h1>
        <p>Access the ticket review and support workspace.</p>
      </div>
      <form className="card auth-card" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <TextField label="Work Email" icon={Mail} name="email"
          type="email" placeholder="you@gmail.com" required autoComplete="email"
          value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <TextField label="Password" icon={Lock} name="password" type="password" required
          autoComplete="current-password" value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <div className="auth-row">
          <label className="checkbox">
            <input type="checkbox" checked={form.remember}
              onChange={(e) => setForm({ ...form, remember: e.target.checked })} />
            Remember me
          </label>
          <Link to="/agent/forgot-password" className="small">Forgot Password?</Link>
        </div>
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Signing in…" : "Sign In"}
        </button>
      </form>
      <p className="auth-switch">
        Not Vaultify staff? <Link to="/signin">Customer sign in</Link>
      </p>
      {invalidEmail && <InvalidEmailDialog onClose={() => setInvalidEmail(false)} />}
    </div>
  );
}