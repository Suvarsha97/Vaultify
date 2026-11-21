import { ChevronRight, ClipboardList, Ticket } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, PageLoader, StatusPill, formatDateTime } from "../../components/ui.jsx";
import { productLabel } from "../../constants.js";

/** My Tickets: every ticket the customer raised, newest activity first. */
export default function MyTickets() {
  const [tickets, setTickets] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api("/tickets/mine").then(setTickets).catch(setError);
  }, []);

  if (error) return <ErrorBanner error={error} />;
  if (!tickets) return <PageLoader />;

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>My Tickets</h1>
          <p className="muted">View and track the status of your support requests.</p>
        </div>
      </div>

      {tickets.length === 0 ? (
        <div className="card">
          <EmptyState icon={ClipboardList} title="No tickets yet">
            When you raise a ticket, you can follow its progress here.{" "}
            <Link to="/tickets/new">Raise your first ticket</Link>
          </EmptyState>
        </div>
      ) : (
        <ul className="ticket-list">
          {tickets.map((t) => (
            <li key={t.ticket_id}>
              <Link
                to={`/my-tickets/${t.ticket_id}`}
                className={`ticket-row${t.action_required ? " ticket-row-action" : ""}`}
              >
                <span className="ticket-row-icon">
                  <Ticket size={20} aria-hidden="true" />
                </span>
                <span className="ticket-row-main">
                  <strong>{t.ticket_id}</strong>
                  <span>{t.subject}</span>
                  <span className="muted small">{productLabel(t.product)}</span>
                </span>
                <span className="ticket-row-meta">
                  <StatusPill label={t.status_label} />
                  <span className="muted small">Updated {formatDateTime(t.updated_at)}</span>
                </span>
                <ChevronRight size={20} className="muted" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}