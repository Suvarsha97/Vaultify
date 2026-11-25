import { Siren } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, Spinner, formatDateTime } from "../../components/ui.jsx";
import { productLabel } from "../../constants.js";

export const INCIDENT_STATUS = {
  suspected: { label: "Suspected", tone: "warning" },
  confirmed: { label: "Confirmed", tone: "danger" },
  resolved: { label: "Resolved", tone: "success" },
  dismissed: { label: "Dismissed", tone: "neutral" },
};
const FILTERS = [["suspected", "Waiting for review"], ["confirmed", "Confirmed"], ["resolved", "Resolved"], ["dismissed", "Dismissed"], ["", "All"]];

export function IncidentStatusPill({ status }) {
  const { label, tone } = INCIDENT_STATUS[status] || { label: status, tone: "neutral" };
  return <span className={`pill pill-${tone}`}>{label}</span>;
}

/** Leads and admins: incidents found by Smart Incident Detection. */
export default function Incidents() {
  const [filter, setFilter] = useState("suspected");
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setRows(null);
    api(`/admin/incidents${filter ? `?status=${filter}` : ""}`).then(setRows).catch(setError);
  }, [filter]);

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><Siren size={26} aria-hidden="true" /> Incidents</h1>
          <p className="muted">
            Many customers reporting the same problem. Found automatically; only a person can
            confirm, dismiss or resolve one.
          </p>
        </div>
      </div>
      <div className="chip-row scope-row">
        {FILTERS.map(([key, label]) => (
          <button key={label} className={`filter-chip${filter === key ? " active" : ""}`} onClick={() => setFilter(key)}>
            {label}
          </button>
        ))}
      </div>
      <ErrorBanner error={error} />
      <div className="card table-wrap">
        {!rows ? <Spinner /> : rows.length === 0 ? (
          <EmptyState icon={Siren} title="No incidents here">
            {filter === "suspected" ? "Nothing is waiting for review." : "Try another filter."}
          </EmptyState>
        ) : (
          <table className="queue-table admin-table">
            <thead>
              <tr><th>Incident</th><th>Title</th><th>Product</th><th>Tickets</th><th>Customers</th><th>Status</th><th>Detected</th></tr>
            </thead>
            <tbody>
              {rows.map((i) => (
                <tr key={i.incident_id}>
                  <td><Link className="ticket-link" to={`/agent/admin/incidents/${i.incident_id}`}>{i.incident_id}</Link></td>
                  <td>
                    {i.title}
                    {i.status === "confirmed" && !i.has_approved_response && (
                      <div className="flag-warning small">No customer update approved yet</div>
                    )}
                  </td>
                  <td>{productLabel(i.category)}</td>
                  <td>{i.ticket_count}</td>
                  <td>{i.customers}</td>
                  <td><IncidentStatusPill status={i.status} /></td>
                  <td className="small nowrap">{formatDateTime(i.detected_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}