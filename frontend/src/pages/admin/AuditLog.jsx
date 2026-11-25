import { ChevronLeft, ChevronRight, ScrollText } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, Spinner, formatDateTime } from "../../components/ui.jsx";
import { AUDIT_LABEL } from "../../constants.js";

const PAGE_SIZE = 25;

function detailsText(details) {
  return Object.entries(details || {})
    .filter(([key, value]) => value != null && key !== "run_id")
    .map(([key, value]) =>
      `${key.replaceAll("_", " ")}: ${typeof value === "object" ? JSON.stringify(value) : value}`)
    .join(" · ");
}

/** Admin: every AI and human action on every ticket, newest first. */
export default function AuditLog() {
  const [filters, setFilters] = useState({ action: "", actor: "", ticket_id: "", days: "30" });
  const [applied, setApplied] = useState(filters);
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const query = new URLSearchParams({ page, page_size: PAGE_SIZE, days: applied.days });
    ["action", "actor", "ticket_id"].forEach((key) => applied[key] && query.set(key, applied[key].trim()));
    setData(null);
    api(`/admin/audit?${query}`).then(setData).catch(setError);
  }, [applied, page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><ScrollText size={26} aria-hidden="true" /> Audit Log</h1>
          <p className="muted">Every action by customers, the AI, the rules and staff, on every ticket.</p>
        </div>
      </div>

      <form className="card admin-filters" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(filters); }}>
        <label>
          <span className="muted small">Action</span>
          <select value={filters.action} onChange={(e) => setFilters({ ...filters, action: e.target.value })}>
            <option value="">All actions</option>
            {Object.entries(AUDIT_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <label>
          <span className="muted small">Who (code)</span>
          <input value={filters.actor} placeholder="e.g. AG-001"
            onChange={(e) => setFilters({ ...filters, actor: e.target.value })} />
        </label>
        <label>
          <span className="muted small">Ticket ID</span>
          <input value={filters.ticket_id} placeholder="e.g. VLT-2026-4587"
            onChange={(e) => setFilters({ ...filters, ticket_id: e.target.value })} />
        </label>
        <label>
          <span className="muted small">Period</span>
          <select value={filters.days} onChange={(e) => setFilters({ ...filters, days: e.target.value })}>
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option>
            <option value="365">Last year</option>
          </select>
        </label>
        <button className="btn btn-primary">Apply</button>
      </form>

      <ErrorBanner error={error} />
      <div className="card table-wrap">
        {!data ? <Spinner /> : data.items.length === 0 ? (
          <EmptyState title="No matching entries">Try a longer period or fewer filters.</EmptyState>
        ) : (
          <table className="queue-table admin-table">
            <thead>
              <tr><th>When</th><th>About</th><th>Who</th><th>Action</th><th>Details</th></tr>
            </thead>
            <tbody>
              {data.items.map((row) => (
                <tr key={row.audit_id}>
                  <td className="small nowrap">{formatDateTime(row.created_at)}</td>
                  <td>
                    {row.ticket_id ? (
                      <Link className="ticket-link" to={`/agent/tickets/${row.ticket_id}`}>{row.ticket_id}</Link>
                    ) : (
                      <span className="small">{row.entity_type} {row.entity_id}</span>
                    )}
                  </td>
                  <td className="small">{row.actor_type}{row.actor_code ? ` · ${row.actor_code}` : ""}</td>
                  <td>{AUDIT_LABEL[row.action] || row.action}</td>
                  <td className="muted small details-cell">{detailsText(row.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {data && pages > 1 && (
          <div className="pager">
            <button className="icon-button" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page">
              <ChevronLeft size={18} />
            </button>
            <span>Page {page} of {pages} · {data.total} entries</span>
            <button className="icon-button" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page">
              <ChevronRight size={18} />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}