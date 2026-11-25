import { useNavigate } from "react-router-dom";
import IncidentBadge from "../../components/IncidentBadge.jsx";
import {
  ConfidenceBadge,
  EmptyState,
  PriorityBadge,
  StatusPill,
  formatDateTime,
} from "../../components/ui.jsx";

/** The ticket table used on the dashboard and the full queue. Click a row to review it. */
export default function QueueTable({ items }) {
  const navigate = useNavigate();
  if (items.length === 0) {
    return <EmptyState title="No tickets match">Try a different filter or search.</EmptyState>;
  }
  return (
    <div className="table-wrap">
      <table className="queue-table">
        <thead>
          <tr>
            <th>Ticket ID</th>
            <th>Customer</th>
            <th>Subject</th>
            <th>Priority</th>
            <th>AI Confidence</th>
            <th>Status</th>
            <th>Assigned To</th>
            <th>Last Updated</th>
          </tr>
        </thead>
        <tbody>
          {items.map((t) => (
            <tr
              key={t.ticket_id}
              onClick={() => navigate(`/agent/tickets/${t.ticket_id}`)}
              onKeyDown={(e) => e.key === "Enter" && navigate(`/agent/tickets/${t.ticket_id}`)}
              tabIndex={0}
            >
              <td className="ticket-link">{t.ticket_id}</td>
              <td>{t.customer_name}</td>
              <td>{t.subject}</td>
              <td><PriorityBadge priority={t.priority} /></td>
              <td><ConfidenceBadge level={t.confidence_level} score={t.confidence_score} /></td>
              <td>
                <StatusPill label={t.status_label} />
                {t.specialist_queue_label && (
                  <div className="muted small">{t.specialist_queue_label}</div>
                )}
                <IncidentBadge incidentId={t.incident_id} status={t.incident_status} />
              </td>
              <td className={t.assigned_agent_name ? "" : "muted"}>
                {t.assigned_agent_name || "Unassigned"}
              </td>
              <td className="muted small">{formatDateTime(t.updated_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}