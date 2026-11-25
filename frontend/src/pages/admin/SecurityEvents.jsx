import { ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, Spinner, formatDateTime } from "../../components/ui.jsx";
import { humanize } from "../../constants.js";

const EVENTS = [
  "login_success", "login_failed", "account_locked", "login_blocked", "logout_all",
  "signup", "email_verified", "verification_failed",
  "password_reset_requested", "password_reset_completed", "password_reset_failed",
  "malware_detected", "staff_created", "staff_updated", "staff_deactivated",
  "card_blocked", "card_unblocked", "step_up_failed",
];
const OUTCOME_TONE = { success: "success", failure: "warning", blocked: "danger" };

/** Admin: sign-ins, lockouts, password resets, malware detections and staff changes. */
export default function SecurityEvents() {
  const [eventType, setEventType] = useState("");
  const [outcome, setOutcome] = useState("");
  const [events, setEvents] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const query = new URLSearchParams({ limit: 100 });
    if (eventType) query.set("event_type", eventType);
    if (outcome) query.set("outcome", outcome);
    setEvents(null);
    api(`/agent/security-events?${query}`).then(setEvents).catch(setError);
  }, [eventType, outcome]);

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><ShieldCheck size={26} aria-hidden="true" /> Security Events</h1>
          <p className="muted">
            The latest 100 events. Emails are masked; passwords, codes and links are never recorded.
          </p>
        </div>
      </div>

      <div className="card admin-filters">
        <label>
          <span className="muted small">Event</span>
          <select value={eventType} onChange={(e) => setEventType(e.target.value)}>
            <option value="">All events</option>
            {EVENTS.map((key) => <option key={key} value={key}>{humanize(key)}</option>)}
          </select>
        </label>
        <label>
          <span className="muted small">Outcome</span>
          <select value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            <option value="">Any outcome</option>
            <option value="success">Success</option>
            <option value="failure">Failure</option>
            <option value="blocked">Blocked</option>
          </select>
        </label>
      </div>

      <ErrorBanner error={error} />
      <div className="card table-wrap">
        {!events ? <Spinner /> : events.length === 0 ? (
          <EmptyState title="No events" />
        ) : (
          <table className="queue-table admin-table">
            <thead>
              <tr><th>When</th><th>Event</th><th>Outcome</th><th>Who</th><th>Email</th><th>IP address</th><th>Details</th></tr>
            </thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.event_id}>
                  <td className="small nowrap">{formatDateTime(e.created_at)}</td>
                  <td>{humanize(e.event_type)}</td>
                  <td><span className={`pill pill-${OUTCOME_TONE[e.outcome] || "neutral"}`}>{e.outcome}</span></td>
                  <td className="small">{e.actor_type}{e.actor_code ? ` · ${e.actor_code}` : ""}</td>
                  <td className="small">{e.email_masked || "—"}</td>
                  <td className="mono small">{e.ip_address || "—"}</td>
                  <td className="muted small details-cell">
                    {Object.entries(e.details || {})
                      .map(([k, v]) => `${k.replaceAll("_", " ")}: ${typeof v === "object" ? JSON.stringify(v) : v}`)
                      .join(" · ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}