// Small shared building blocks used across every screen.
import { CircleAlert, Eye, EyeOff, LoaderCircle } from "lucide-react";
import { useState } from "react";

export function Spinner({ label = "Loading" }) {
  return (
    <span className="spinner" role="status">
      <LoaderCircle size={18} className="spin" aria-hidden="true" />
      <span>{label}…</span>
    </span>
  );
}

export function PageLoader() {
  return (
    <div className="page-loader">
      <Spinner />
    </div>
  );
}

/** Shows an API error in plain words. Server errors also show the trace ID for support. */
export function ErrorBanner({ error }) {
  if (!error) return null;
  return (
    <div className="error-banner" role="alert">
      <CircleAlert size={18} aria-hidden="true" />
      <div>
        <div>{error.message}</div>
        {error.traceId && error.status >= 500 && (
          <div className="error-trace">Reference: {error.traceId}</div>
        )}
      </div>
    </div>
  );
}

export function EmptyState({ icon: Icon, title, children }) {
  return (
    <div className="empty-state">
      {Icon && <Icon size={32} aria-hidden="true" />}
      <h3>{title}</h3>
      {children && <p>{children}</p>}
    </div>
  );
}

const PILL_TONE = {
  Resolved: "success",
  Approved: "success",
  "Action Required": "warning",
  "Awaiting Customer": "warning",
  "Info Received": "success",
  "Manual Triage": "danger",
  Escalated: "danger",
  Reopened: "warning",
  Rejected: "danger",
  Closed: "neutral",
};

export function StatusPill({ label }) {
  return <span className={`pill pill-${PILL_TONE[label] || "waiting"}`}>{label}</span>;
}

export function PriorityBadge({ priority }) {
  return <span className={`priority priority-${priority?.toLowerCase()}`}>{priority}</span>;
}

export function ConfidenceBadge({ level, score }) {
  if (!level) return <span className="muted">—</span>;
  const text = level[0].toUpperCase() + level.slice(1);
  return (
    <span className={`confidence confidence-${level}`}>
      {text}
      {score != null && ` (${score.toFixed(2)})`}
    </span>
  );
}

export function Avatar({ name, size = 36 }) {
  const initials = (name || "?")
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <span className="avatar" style={{ width: size, height: size }} aria-hidden="true">
      {initials}
    </span>
  );
}

/** A labelled input with an optional icon; password fields get a show/hide button. */
export function TextField({ label, icon: Icon, type = "text", hint, ...props }) {
  const [visible, setVisible] = useState(false);
  const isPassword = type === "password";
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <span className="field-box">
        {Icon && <Icon size={18} className="field-icon" aria-hidden="true" />}
        <input type={isPassword && visible ? "text" : type} {...props} />
        {isPassword && (
          <button
            type="button"
            className="field-toggle"
            onClick={() => setVisible((v) => !v)}
            aria-label={visible ? "Hide password" : "Show password"}
          >
            {visible ? <EyeOff size={18} /> : <Eye size={18} />}
          </button>
        )}
      </span>
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function formatDateTime(value) {
  return new Date(value).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}