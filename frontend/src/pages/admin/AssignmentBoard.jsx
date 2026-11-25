import { ChevronLeft, ChevronRight, Shuffle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, PriorityBadge, Spinner, StatusPill, formatDateTime } from "../../components/ui.jsx";

const PAGE_SIZE = 25;

/** Admins and leads: who is working on which ticket, workloads, and (bulk) reassignment. */
export default function AssignmentBoard() {
  const [filter, setFilter] = useState({ who: "all", view: "open" });
  const [page, setPage] = useState(1);
  const [board, setBoard] = useState(null);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState([]);
  const [target, setTarget] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    const query = new URLSearchParams({ view: filter.view, page, page_size: PAGE_SIZE });
    if (filter.who === "unassigned") query.set("unassigned", "true");
    else if (filter.who !== "all") query.set("agent", filter.who);
    setBoard(null);
    api(`/admin/assignments?${query}`).then(setBoard).catch(setError);
  }, [filter, page]);
  useEffect(() => { load(); }, [load]);

  const toggle = (id) =>
    setSelected((list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]));

  async function reassign() {
    setBusy(true);
    setError(null);
    try {
      const outcome = await api("/admin/assignments/bulk", {
        method: "POST",
        body: { ticket_ids: selected, agent_code: target || null },
      });
      setResult(outcome);
      setSelected([]);
      load();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const pages = board ? Math.max(1, Math.ceil(board.total / PAGE_SIZE)) : 1;

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><Shuffle size={26} aria-hidden="true" /> Ticket Assignment</h1>
          <p className="muted">Who is working on what. Select tickets to reassign them together.</p>
        </div>
      </div>

      {board && (
        <div className="workload-strip">
          <button className={`workload-chip${filter.who === "unassigned" ? " active" : ""}`}
            onClick={() => { setPage(1); setFilter({ ...filter, who: "unassigned" }); }}>
            <strong>{board.unassigned_open}</strong> Unassigned
          </button>
          {board.workload.map((w) => (
            <button key={w.agent_code} className={`workload-chip${filter.who === w.agent_code ? " active" : ""}`}
              onClick={() => { setPage(1); setFilter({ ...filter, who: w.agent_code }); }}>
              <strong>{w.open}</strong> {w.display_name}
            </button>
          ))}
          <button className={`workload-chip${filter.who === "all" ? " active" : ""}`}
            onClick={() => { setPage(1); setFilter({ ...filter, who: "all" }); }}>
            Everyone
          </button>
          <select className="workload-view" value={filter.view}
            onChange={(e) => { setPage(1); setFilter({ ...filter, view: e.target.value }); }}>
            <option value="open">Open tickets</option>
            <option value="all">All tickets</option>
          </select>
        </div>
      )}

      {selected.length > 0 && board && (
        <div className="card bulk-bar">
          <strong>{selected.length} selected</strong>
          <span>Assign to</span>
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">Nobody (unassign)</option>
            {board.workload.map((w) => <option key={w.agent_code} value={w.agent_code}>{w.display_name}</option>)}
          </select>
          <button className="btn btn-primary btn-small" disabled={busy} onClick={reassign}>
            {busy ? "Saving…" : "Apply"}
          </button>
          <button className="btn btn-outline btn-small" onClick={() => setSelected([])}>Clear</button>
        </div>
      )}
      {result && (
        <div className="notice" role="status">
          Updated {result.updated.length} ticket(s).
          {Object.keys(result.skipped).length > 0 && (
            <> Not changed: {Object.entries(result.skipped).map(([id, why]) => `${id} (${why})`).join(", ")}.</>
          )}
        </div>
      )}
      <ErrorBanner error={error} />

      <div className="card table-wrap">
        {!board ? <Spinner /> : board.items.length === 0 ? <EmptyState title="No tickets here" /> : (
          <table className="queue-table admin-table">
            <thead>
              <tr><th aria-label="Select" /><th>Ticket</th><th>Customer</th><th>Subject</th><th>Priority</th>
                <th>Status</th><th>Assigned to</th><th>Updated</th></tr>
            </thead>
            <tbody>
              {board.items.map((t) => (
                <tr key={t.ticket_id} className={selected.includes(t.ticket_id) ? "row-selected" : ""}>
                  <td>
                    <input type="checkbox" aria-label={`Select ${t.ticket_id}`} disabled={t.status === "closed"}
                      checked={selected.includes(t.ticket_id)} onChange={() => toggle(t.ticket_id)} />
                  </td>
                  <td><Link className="ticket-link" to={`/agent/tickets/${t.ticket_id}`}>{t.ticket_id}</Link></td>
                  <td>{t.customer_name}</td>
                  <td>{t.subject}</td>
                  <td><PriorityBadge priority={t.priority} /></td>
                  <td>
                    <StatusPill label={t.status_label} />
                    {t.specialist_queue_label && <div className="muted small">{t.specialist_queue_label}</div>}
                  </td>
                  <td className={t.assigned_agent_name ? "" : "muted"}>{t.assigned_agent_name || "Unassigned"}</td>
                  <td className="small nowrap">{formatDateTime(t.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {board && pages > 1 && (
          <div className="pager">
            <button className="icon-button" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page">
              <ChevronLeft size={18} />
            </button>
            <span>Page {page} of {pages} · {board.total} tickets</span>
            <button className="icon-button" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page">
              <ChevronRight size={18} />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}