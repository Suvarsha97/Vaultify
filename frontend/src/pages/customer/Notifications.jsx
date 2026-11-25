import { AlertOctagon, AlertTriangle, Bell, CheckCheck, Info, MessageCircle, Ticket } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, PageLoader, formatDateTime } from "../../components/ui.jsx";

const SEVERITY = {
  critical: { icon: AlertOctagon, label: "Important" },
  warning: { icon: AlertTriangle, label: "Heads-up" },
  info: { icon: Info, label: "Info" },
};

/** Ask Penny about one alert: she explains it from the customer's own saved data. */
export function askPenny(message) {
  window.dispatchEvent(new CustomEvent("vaultify:ask-penny", { detail: message }));
}

/** The customer's alerts: payment shortfalls, bills due, low balance, card changes. */
export default function Notifications() {
  const [data, setData] = useState(null);
  const [waiting, setWaiting] = useState(0);
  const [error, setError] = useState(null);

  useEffect(() => {
    api("/me/notifications").then(setData).catch(setError);
    api("/tickets/mine")
      .then((tickets) => setWaiting(tickets.filter((t) => t.action_required).length))
      .catch(() => {});
  }, []);

  async function markRead(note) {
    if (note.read_at) return;
    try {
      const updated = await api(`/me/notifications/${note.notification_id}/read`, { method: "POST" });
      setData((d) => ({
        items: d.items.map((n) => (n.notification_id === updated.notification_id ? updated : n)),
        unread: Math.max(0, d.unread - 1),
      }));
      window.dispatchEvent(new Event("vaultify:notifications-changed"));
    } catch (err) {
      setError(err);
    }
  }

  async function markAll() {
    try {
      setData(await api("/me/notifications/read-all", { method: "POST" }));
      window.dispatchEvent(new Event("vaultify:notifications-changed"));
    } catch (err) {
      setError(err);
    }
  }

  if (error && !data) return <ErrorBanner error={error} />;
  if (!data) return <PageLoader />;

  // Unread first, the most important first, then the newest.
  const RANK = { critical: 0, warning: 1, info: 2 };
  const items = [...data.items].sort(
    (a, b) =>
      Number(Boolean(a.read_at)) - Number(Boolean(b.read_at)) ||
      (RANK[a.severity] ?? 3) - (RANK[b.severity] ?? 3) ||
      new Date(b.created_at) - new Date(a.created_at),
  );

  return (
    <div className="page notifications-page">
      <div className="page-heading">
        <div>
          <h1><Bell size={26} aria-hidden="true" /> Notifications</h1>
          <p className="muted">Alerts about your payments, balance and cards (simulated demo data).</p>
        </div>
        {data.unread > 0 && (
          <button className="btn btn-outline" onClick={markAll}><CheckCheck size={16} /> Mark all as read</button>
        )}
      </div>

      {waiting > 0 && (
        <Link to="/my-tickets" className="card notification notification-ticket">
          <Ticket size={20} aria-hidden="true" />
          <div>
            <strong>{waiting} ticket{waiting > 1 ? "s need" : " needs"} your reply</strong>
            <p className="muted small">Open My Tickets to answer our team.</p>
          </div>
        </Link>
      )}

      {items.length === 0 ? (
        <div className="card"><EmptyState icon={Bell} title="No alerts">You&apos;re all caught up.</EmptyState></div>
      ) : (
        <ul className="notification-list">
          {items.map((n) => {
            const { icon: Icon, label } = SEVERITY[n.severity] || SEVERITY.info;
            return (
              <li key={n.notification_id}
                className={`card notification notification-${n.severity}${n.read_at ? " is-read" : ""}`}
                onClick={() => markRead(n)}>
                <Icon size={20} aria-hidden="true" />
                <div className="notification-body">
                  <div className="notification-head">
                    <strong>{n.title}</strong>
                    {!n.read_at && <span className="unread-dot" aria-label="Unread" />}
                  </div>
                  <p>{n.message}</p>
                  <div className="notification-foot">
                    <span className="muted small">{label} · {formatDateTime(n.created_at)}</span>
                    <button className="btn btn-outline btn-small"
                      onClick={(e) => { e.stopPropagation(); markRead(n); askPenny(`Explain my alert: ${n.title}`); }}>
                      <MessageCircle size={14} /> Ask Penny about this
                    </button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}