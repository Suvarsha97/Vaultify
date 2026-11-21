import { Headset, Lock, Mail } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import Logo from "../../components/Logo.jsx";
import { ErrorBanner, TextField } from "../../components/ui.jsx";
import { useAuth } from "../../auth/AuthContext.jsx";

/** Support Agent Portal sign-in. Customer accounts cannot sign in here. */
export default function AgentSignIn() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "", remember: false });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn("agent", form.email, form.password, form.remember);
      navigate(location.state?.from || "/agent", { replace: true });
    } catch (err) {
      setError(err);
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
        <TextField label="Work Email" icon={Mail} type="email" required autoComplete="email"
          value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <TextField label="Password" icon={Lock} type="password" required
          autoComplete="current-password" value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <label className="checkbox">
          <input type="checkbox" checked={form.remember}
            onChange={(e) => setForm({ ...form, remember: e.target.checked })} />
          Remember me
        </label>
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Signing in…" : "Sign In"}
        </button>
      </form>
      <p className="auth-switch">
        Not Vaultify staff? <Link to="/signin">Customer sign in</Link>
      </p>
    </div>
  );
}