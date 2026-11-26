import {
  CircleCheck,
  CircleX,
  Clock,
  Hourglass,
  Inbox,
  TriangleAlert,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import IncidentGroupsBanner from "../../components/IncidentGroupsBanner.jsx";
import { ErrorBanner, PageLoader } from "../../components/ui.jsx";
import QueueTable from "./QueueTable.jsx";

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

/** "Good morning, Suvarsha! Here's your ticket review overview." */
export default function AgentDashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState(null);
  const [queue, setQueue] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all([
      api("/agent/dashboard"),
      api("/agent/tickets?page_size=5"),
      api("/observability/alerts"),
    ])
      .then(([s, q, a]) => {
        setStats(s);
        setQueue(q);
        setAlerts(a.alerts);
      })
      .catch(setError);
  }, []);

  if (error) return <ErrorBanner error={error} />;
  if (!stats) return <PageLoader />;

  const cards = [
    { label: "Total Tickets", value: stats.total_tickets, note: `+${stats.created_today} today`, icon: Inbox },
    { label: "Pending Review", value: stats.pending_review, icon: Hourglass, tone: "warning" },
    { label: "Approved", value: stats.approved, icon: CircleCheck, tone: "success" },
    { label: "Rejected", value: stats.rejected, icon: CircleX, tone: "danger" },
    {
      label: "Avg. Review Time",
      value: stats.avg_review_minutes != null ? `${stats.avg_review_minutes} min` : "—",
      icon: Clock,
    },
  ];

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>{greeting()}, {user.display_name.split(" ")[0]}! 👋</h1>
          <p className="muted">Here&apos;s your ticket review overview.</p>
        </div>
      </div>

      {alerts.map((alert) => (
        <Link key={alert.code} to="/agent/observability"
          className={`alert-banner alert-${alert.severity}`}>
          <TriangleAlert size={18} aria-hidden="true" />
          <span>{alert.message}</span>
        </Link>
      ))}

      <IncidentGroupsBanner />

      <div className="stat-grid">
        {cards.map(({ label, value, note, icon: Icon, tone }) => (
          <div key={label} className={`card stat-card${tone ? ` stat-${tone}` : ""}`}>
            <Icon size={22} aria-hidden="true" />
            <span className="stat-label">{label}</span>
            <strong className="stat-value">{value}</strong>
            {note && <span className="muted small">{note}</span>}
          </div>
        ))}
      </div>

      <div className="card">
        <div className="card-heading">
          <h2>Ticket Queue</h2>
          <Link to="/agent/queue">View all {queue.total} open tickets →</Link>
        </div>
        <QueueTable items={queue.items} />
      </div>
    </div>
  );
}