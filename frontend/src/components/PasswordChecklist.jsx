import { CircleCheck, Circle, ShieldAlert } from "lucide-react";
import { passwordChecks } from "../passwordPolicy.js";

/** "Create a Strong Password": a live checklist under the password field. */
export default function PasswordChecklist({ password, fullName, email }) {
  const checks = passwordChecks(password, fullName, email);
  return (
    <div className="password-help">
      <strong>Create a strong password</strong>
      <ul className="password-checks" aria-live="polite">
        {checks.map(({ label, ok }) => (
          <li key={label} className={ok ? "check-ok" : undefined}>
            {ok ? <CircleCheck size={16} aria-hidden="true" /> : <Circle size={16} aria-hidden="true" />}
            {label}
          </li>
        ))}
      </ul>
      <p className="muted small">Use a password that is unique to your Vaultify account.</p>
      <p className="security-tip">
        <ShieldAlert size={16} aria-hidden="true" />
        <span>
          <strong>Security tip:</strong> never share your password or OTP with anyone, including
          someone claiming to represent Vaultify.
        </span>
      </p>
    </div>
  );
}