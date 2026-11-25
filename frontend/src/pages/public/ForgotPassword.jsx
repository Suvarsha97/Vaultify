import { KeyRound, Mail, MailCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import InvalidEmailDialog from "../../components/InvalidEmailDialog.jsx";
import Logo from "../../components/Logo.jsx";
import { ErrorBanner, TextField } from "../../components/ui.jsx";
import { api } from "../../api/client.js";
import { isAllowedEmail, isDomainError } from "../../constants.js";

/** "Forgot Password?": ask for a reset link by email (customers, or staff with `staff`). */
export default function ForgotPassword({ staff = false }) {
  const endpoint = staff ? "/auth/agent/forgot-password" : "/auth/forgot-password";
  const signIn = staff ? "/agent/signin" : "/signin";
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [invalidEmail, setInvalidEmail] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get("email") || "").trim();
    if (!isAllowedEmail(value)) {
      setInvalidEmail(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api(endpoint, { method: "POST", body: { email: value } });
      setSent(result.message); // the same message whether or not the account exists
    } catch (err) {
      if (isDomainError(err)) setInvalidEmail(true);
      else setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-heading">
        <div className="brand brand-lg">
          <Logo size={40} /> Vaultify
        </div>
        <div className="agent-signin-art" aria-hidden="true">
          {sent ? <MailCheck size={52} /> : <KeyRound size={52} />}
        </div>
        <h1>{sent ? "Check your email" : "Forgot your password?"}</h1>
        <p>
          {sent
            ? "Follow the link in the email to choose a new password."
            : staff
              ? "Enter your Vaultify staff email and we will send you a link to reset your password."
              : "Enter your registered email address and we will send you a link to reset it."}
        </p>
      </div>
      {sent ? (
        <div className="card auth-card">
          <div className="notice">{sent}</div>
          <p className="muted small">
            No email after a few minutes? Check your spam folder, or try again in a minute.
          </p>
          <Link className="btn btn-primary btn-block" to={signIn}>Back to Sign In</Link>
        </div>
      ) : (
        <form className="card auth-card" onSubmit={handleSubmit}>
          <ErrorBanner error={error} />
          <TextField label="Email Address" icon={Mail} name="email" type="email"
            placeholder="you@gmail.com" required autoComplete="email" value={email}
            onChange={(e) => setEmail(e.target.value)} />
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "Sending…" : "Send reset link"}
          </button>
        </form>
      )}
      <p className="auth-switch">
        Remembered it? <Link to={signIn}>Sign In</Link>
      </p>
      {invalidEmail && <InvalidEmailDialog onClose={() => setInvalidEmail(false)} />}
    </div>
  );
}