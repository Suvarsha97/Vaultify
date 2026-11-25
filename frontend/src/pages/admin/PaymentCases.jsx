import { ClipboardCheck, Wallet } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import { EmptyState, ErrorBanner, PriorityBadge, Spinner, StatusPill, formatDateTime } from "../../components/ui.jsx";
import { humanize, productLabel } from "../../constants.js";

const OUTCOMES = [
  ["refund_initiated", "Refund initiated"],
  ["chargeback_raised", "Chargeback raised"],
  ["card_replaced", "Card replaced"],
  ["merchant_contacted", "Merchant contacted"],
  ["no_fault_found", "No fault found"],
];
const outcomeLabel = (value) => OUTCOMES.find(([key]) => key === value)?.[1] || value;

function OutcomeDialog({ caseRow, onClose, onDone }) {
  const [form, setForm] = useState({ outcome: "refund_initiated", note: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onDone(await api(`/admin/tickets/${caseRow.ticket_id}/payment-outcome`, { method: "POST", body: form }));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Modal title={`Record outcome · ${caseRow.ticket_id}`} icon={ClipboardCheck} onClose={onClose} busy={busy}
      subtitle="Recorded in the ticket's history. Simulated: no real money is moved.">
      <form className="modal-form" onSubmit={submit}>
        <ErrorBanner error={error} />
        <label className="field">
          <span className="field-label">Outcome *</span>
          <span className="field-box">
            <select value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })}>
              {OUTCOMES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </span>
        </label>
        <label className="field">
          <span className="field-label">Note *</span>
          <span className="field-box field-box-area">
            <textarea rows={3} required minLength={5} maxLength={500} value={form.note}
              onChange={(e) => setForm({ ...form, note: e.target.value })} />
          </span>
        </label>
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy || form.note.trim().length < 5}>
            {busy ? <Spinner label="Saving" /> : "Record outcome"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>Cancel</button>
        </div>
      </form>
    </Modal>
  );
}

/** Admin: card and payment tickets, and how each case ended. */
export default function PaymentCases() {
  const [view, setView] = useState("open");
  const [cases, setCases] = useState(null);
  const [error, setError] = useState(null);
  const [dialog, setDialog] = useState(null);
  const [notice, setNotice] = useState("");

  const load = useCallback(() => {
    setCases(null);
    api(`/admin/payment-cases?view=${view}`).then(setCases).catch(setError);
  }, [view]);
  useEffect(() => { load(); }, [load]);

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><Wallet size={26} aria-hidden="true" /> Payment Cases</h1>
          <p className="muted">Card and payment tickets. Card actions are on each customer&apos;s page.</p>
        </div>
      </div>
      <div className="chip-row scope-row">
        {[["open", "Open cases"], ["all", "All cases"]].map(([key, label]) => (
          <button key={key} className={`filter-chip${view === key ? " active" : ""}`} onClick={() => setView(key)}>
            {label}
          </button>
        ))}
      </div>
      {notice && <div className="notice" role="status">{notice}</div>}
      <ErrorBanner error={error} />
      <div className="card table-wrap">
        {!cases ? <Spinner /> : cases.length === 0 ? <EmptyState title="No cases" /> : (
          <table className="queue-table admin-table">
            <thead>
              <tr><th>Ticket</th><th>Customer</th><th>Subject</th><th>Priority</th><th>Status</th>
                <th>Assigned to</th><th>Outcome</th><th aria-label="Actions" /></tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.ticket_id}>
                  <td>
                    <Link className="ticket-link" to={`/agent/tickets/${c.ticket_id}`}>{c.ticket_id}</Link>
                    <div className="muted small">{formatDateTime(c.created_at)}</div>
                  </td>
                  <td><Link to={`/agent/admin/customers/${c.customer_id}`}>{c.customer_name}</Link></td>
                  <td>
                    {c.subject}
                    <div className="muted small">{productLabel(c.product)}{c.intent ? ` · ${humanize(c.intent)}` : ""}</div>
                  </td>
                  <td><PriorityBadge priority={c.priority} /></td>
                  <td><StatusPill label={c.status_label} /></td>
                  <td className={c.assigned_agent_name ? "" : "muted"}>{c.assigned_agent_name || "Unassigned"}</td>
                  <td>{c.latest_outcome ? outcomeLabel(c.latest_outcome) : <span className="muted">—</span>}</td>
                  <td className="admin-actions">
                    <button className="btn btn-outline btn-small" onClick={() => setDialog(c)}>Record outcome</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {dialog && (
        <OutcomeDialog caseRow={dialog} onClose={() => setDialog(null)}
          onDone={(row) => { setDialog(null); setNotice(`Outcome recorded for ${row.ticket_id}.`); load(); }} />
      )}
    </div>
  );
}