import { MailCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import Logo from "../../components/Logo.jsx";
import { ErrorBanner } from "../../components/ui.jsx";
import { useAuth } from "../../auth/AuthContext.jsx";

/** Create Account, step 2: enter the 6-digit code that was emailed. */
export default function VerifyEmail() {
  const { verifyEmail, resendCode } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const email = location.state?.email;
  const [code, setCode] = useState("");
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [wait, setWait] = useState(location.state?.waitSeconds ?? 0);

  useEffect(() => {
    if (wait <= 0) return undefined;
    const timer = setTimeout(() => setWait((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  if (!email) return <Navigate to="/signup" replace />;

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await verifyEmail(email, code);
      navigate("/home", { replace: true, state: { welcome: true } });
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  async function handleResend() {
    setError(null);
    setNotice("");
    try {
      const sent = await resendCode(email);
      setNotice("A new code is on its way. Check your inbox (and the spam folder).");
      setWait(sent.resend_after_seconds);
      setCode("");
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-heading">
        <div className="brand brand-lg">
          <Logo size={40} /> Vaultify
        </div>
        <div className="agent-signin-art" aria-hidden="true">
          <MailCheck size={52} />
        </div>
        <h1>Verify your email</h1>
        <p>
          We sent a 6-digit code to <strong>{email}</strong>. Enter it below to finish creating
          your account.
        </p>
      </div>
      <form className="card auth-card" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        {notice && <div className="notice">{notice}</div>}
        <label className="field">
          <span className="field-label">Verification code</span>
          <span className="field-box">
            <input
              className="code-input"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              inputMode="numeric"
              autoComplete="one-time-code"
              placeholder="••••••"
              aria-label="6-digit verification code"
              autoFocus
            />
          </span>
          <span className="field-hint">The code expires in 10 minutes.</span>
        </label>
        <button className="btn btn-primary btn-block" disabled={busy || code.length !== 6}>
          {busy ? "Verifying…" : "Verify and create account"}
        </button>
        <button type="button" className="btn btn-outline btn-block" onClick={handleResend}
          disabled={wait > 0}>
          {wait > 0 ? `Resend code in ${wait}s` : "Resend code"}
        </button>
      </form>
      <p className="auth-switch">
        Wrong email address? <Link to="/signup">Start again</Link>
      </p>
    </div>
  );
}