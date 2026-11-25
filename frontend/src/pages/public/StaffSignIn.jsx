import { Lock, Mail, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import InvalidEmailDialog from "../../components/InvalidEmailDialog.jsx";
import Logo from "../../components/Logo.jsx";
import { ErrorBanner, TextField } from "../../components/ui.jsx";
import { useAuth } from "../../auth/AuthContext.jsx";
import { isAllowedEmail, isDomainError } from "../../constants.js";

/** Where a staff member lands after signing in. The role comes from the server's /auth/me
 * (read from the signed token and the staff record), never from anything chosen on this page. */
export function staffHome(role) {
  return role === "admin" ? "/agent/admin" : "/agent";
}

/** Only admins may return to an admin page they were sent away from. */
function allowedReturn(path, role) {
  if (!path || !path.startsWith("/agent")) return null;
  if (path.startsWith("/agent/admin") && role !== "admin") return null;
  return path;
}

/** Staff Portal sign-in for agents, leads and admins. Customer accounts cannot sign in here:
 * this page only calls the staff sign-in endpoint, which checks the staff table. */
export default function StaffSignIn() {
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
      const me = await signIn("agent", email, password, form.remember);
      const target = allowedReturn(location.state?.from, me.role) || staffHome(me.role);
      navigate(target, { replace: true });
    } catch (err) {
      if (isDomainError(err)) setInvalidEmail(true);
      else setError(err);
      setBusy(false);
    }
  }

  return (
    <div className="auth-page staff-auth">
      <div className="auth-heading">
        <div className="brand brand-lg">
          <Logo size={40} /> Vaultify
        </div>
        <span className="hero-tag staff-tag">
          <ShieldCheck size={14} aria-hidden="true" /> Staff Portal
        </span>
        <div className="agent-signin-art" aria-hidden="true">
          <ShieldCheck size={56} />
        </div>
        <h1>Staff Sign In</h1>
        <p>For Vaultify support agents and administrators. Use your staff email and password.</p>
      </div>
      <form className="card auth-card staff-card" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <TextField label="Staff Email" icon={Mail} name="email"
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
          {busy ? "Signing in…" : "Sign In to Staff Portal"}
        </button>
        <p className="muted small staff-note">
          Admins open the Admin Portal and agents the Agent Console, based on the role on your
          staff account.
        </p>
      </form>
      <p className="auth-switch">
        Not staff? <Link to="/signin">Customer sign in</Link>
      </p>
      {invalidEmail && <InvalidEmailDialog onClose={() => setInvalidEmail(false)} />}
    </div>
  );
}