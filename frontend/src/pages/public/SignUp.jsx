import { Lock, Mail, User } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import AlreadyRegisteredDialog from "../../components/AlreadyRegisteredDialog.jsx";
import InvalidEmailDialog from "../../components/InvalidEmailDialog.jsx";
import Logo from "../../components/Logo.jsx";
import PasswordChecklist from "../../components/PasswordChecklist.jsx";
import { ErrorBanner, TextField } from "../../components/ui.jsx";
import { useAuth } from "../../auth/AuthContext.jsx";
import { isAllowedEmail } from "../../constants.js";
import { passwordChecks } from "../../passwordPolicy.js";

/** "Create Your Account". The API applies the same email and password rules again. */
export default function SignUp() {
  const { signUp } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [invalidEmail, setInvalidEmail] = useState(false);
  const [alreadyRegistered, setAlreadyRegistered] = useState(false);

  const mismatch = form.confirm.length > 0 && form.password !== form.confirm;
  const strong = passwordChecks(form.password, form.name, form.email).every((c) => c.ok);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!isAllowedEmail(form.email)) {
      setInvalidEmail(true); // checked again by the API
      return;
    }
    if (mismatch || !strong) return;
    setBusy(true);
    setError(null);
    try {
      const started = await signUp(form.name, form.email, form.password);
      navigate("/verify-email", {
        state: { email: started.email, waitSeconds: started.resend_after_seconds },
      });
    } catch (err) {
      if (err.status === 409) setAlreadyRegistered(true);
      else if (err.message.startsWith("Invalid email")) setInvalidEmail(true);
      else setError(err);
      setBusy(false);
    }
  }

  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  return (
    <div className="auth-page">
      <div className="auth-heading">
        <div className="brand brand-lg">
          <Logo size={40} /> Vaultify
        </div>
        <h1>Create Your Account</h1>
        <p>Join Vaultify to raise tickets and get support.</p>
      </div>
      <form className="card auth-card" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <TextField label="Full Name" icon={User} required minLength={2} maxLength={120}
          autoComplete="name" value={form.name} onChange={update("name")} />
        <TextField label="Email Address" icon={Mail} type="email" placeholder="you@gmail.com"
          required autoComplete="email" value={form.email} onChange={update("email")} />
        <TextField label="Create Password" icon={Lock} type="password" required minLength={8}
          maxLength={72} autoComplete="new-password" value={form.password}
          onChange={update("password")} />
        <PasswordChecklist password={form.password} fullName={form.name} email={form.email} />
        <TextField label="Confirm Password" icon={Lock} type="password" required
          autoComplete="new-password" value={form.confirm} onChange={update("confirm")}
          hint={mismatch ? "The passwords do not match." : undefined} />
        <button className="btn btn-primary btn-block" disabled={busy || mismatch || !strong}>
          {busy ? "Creating your account…" : "Create Account"}
        </button>
      </form>
      <p className="auth-switch">
        Already have an account? <Link to="/signin">Sign In</Link>
      </p>
      {invalidEmail && <InvalidEmailDialog onClose={() => setInvalidEmail(false)} />}
      {alreadyRegistered && (
        <AlreadyRegisteredDialog email={form.email} onClose={() => setAlreadyRegistered(false)} />
      )}
    </div>
  );
}