import { Lock, Mail } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import InvalidEmailDialog from "../../components/InvalidEmailDialog.jsx";
import Logo from "../../components/Logo.jsx";
import { ErrorBanner, TextField } from "../../components/ui.jsx";
import { useAuth } from "../../auth/AuthContext.jsx";
import { isAllowedEmail, isDomainError } from "../../constants.js";

/** Customer sign-in ("Welcome Back!"). */
export default function SignIn() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // Coming from "Already registered"? Start with that email filled in.
  const [form, setForm] = useState({
    email: location.state?.email || "",
    password: "",
    remember: false,
  });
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
      await signIn("customer", email, password, form.remember);
      navigate(location.state?.from || "/home", { replace: true });
    } catch (err) {
      if (err.status === 403) {
        // Right password, but the email was never verified: finish verification first.
        navigate("/verify-email", { state: { email: email.toLowerCase() } });
        return;
      }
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
        <h1>Welcome Back!</h1>
        <p>Sign in to continue to your Vaultify account.</p>
      </div>
      <form className="card auth-card" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <TextField
          label="Email Address"
          icon={Mail}
          name="email"
          type="email" placeholder="you@gmail.com"
          autoComplete="email"
          required
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
        />
        <TextField
          label="Password"
          icon={Lock}
          name="password"
          type="password"
          autoComplete="current-password"
          required
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
        />
        <div className="auth-row">
          <label className="checkbox">
            <input
              type="checkbox"
              checked={form.remember}
              onChange={(e) => setForm({ ...form, remember: e.target.checked })}
            />
            Remember me
          </label>
          <Link to="/forgot-password" className="small">Forgot Password?</Link>
        </div>
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Signing in…" : "Sign In"}
        </button>
        <p className="staff-switch">
          Not a customer? <Link to="/staff/signin">Sign in to Staff Portal</Link>
        </p>
      </form>
      <p className="auth-switch">
        Don&apos;t have an account? <Link to="/signup">Create Account</Link>
      </p>
      {invalidEmail && <InvalidEmailDialog onClose={() => setInvalidEmail(false)} />}
    </div>
  );
}