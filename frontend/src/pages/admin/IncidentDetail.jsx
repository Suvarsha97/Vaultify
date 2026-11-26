import { ArrowLeft, Bot, CheckCircle2, CircleSlash, History, Link2, Megaphone, ShieldCheck, Ticket, Unlink, Wrench } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import { ErrorBanner, PageLoader, Spinner, StatusPill, formatDateTime } from "../../components/ui.jsx";
import { AUDIT_LABEL, productLabel } from "../../constants.js";
import { IncidentStatusPill } from "./Incidents.jsx";

const ACTIONS = {
  confirm: { label: "Confirm incident", icon: CheckCircle2, className: "btn-danger",
    text: "Confirm that this is a real problem affecting customers. If an update is approved, affected customers are told and Penny can mention it." },
  dismiss: { label: "Dismiss", icon: CircleSlash, className: "btn-outline",
    text: "Not a real incident (e.g. a coincidence). It stays in the history and takes no new tickets." },
  resolve: { label: "Mark resolved", icon: Wrench, className: "btn-primary",
    text: "The problem is fixed. Affected customers are told. Tickets still waiting for an answer can be answered all at once from Incident Groups, with one reply." },
};

function ActionDialog({ action, onClose, onConfirm, busy }) {
  const [note, setNote] = useState("");
  const { label, icon, text, className } = ACTIONS[action];
  return (
    <Modal title={label} icon={icon} onClose={onClose} busy={busy} subtitle={text}>
      <form className="modal-form" onSubmit={(e) => { e.preventDefault(); onConfirm(note); }}>
        <label className="field">
          <span className="field-label">Note (optional, kept in the history)</span>
          <span className="field-box field-box-area">
            <textarea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          </span>
        </label>
        <div className="button-row">
          <button className={`btn ${className}`} disabled={busy}>{busy ? <Spinner label="Saving" /> : label}</button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>Cancel</button>
        </div>
      </form>
    </Modal>
  );
}

function historyText(h) {
  const d = h.details || {};
  const parts = [];
  if (d.tickets) parts.push(`${d.tickets} tickets from ${d.customers} customers`);
  if (d.similarity != null) parts.push(`similarity ${d.similarity}`);
  if (d.note) parts.push(`“${d.note}”`);
  if (d.manual) parts.push("linked by hand");
  if (d.unlinked) parts.push("unlinked");
  if (d.edited != null) parts.push(d.edited ? "edited before approval" : "AI draft approved as is");
  return parts.join(" · ");
}

/** Review one incident: the AI's summary, linked tickets, the customer update, decisions. */
export default function IncidentDetail() {
  const { incidentId } = useParams();
  const [incident, setIncident] = useState(null);
  const [draft, setDraft] = useState("");
  const [linkId, setLinkId] = useState("");
  const [dialog, setDialog] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");

  const show = useCallback((data) => {
    setIncident(data);
    setDraft(data.approved_response || data.suggested_response);
  }, []);

  useEffect(() => {
    api(`/admin/incidents/${incidentId}`).then(show).catch(setError);
  }, [incidentId, show]);

  async function run(path, options, message) {
    setBusy(true);
    setError(null);
    try {
      show(await api(`/admin/incidents/${incidentId}${path}`, options));
      setNotice(message);
      setDialog(null);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (error && !incident) return <ErrorBanner error={error} />;
  if (!incident) return <PageLoader />;

  const open = ["suspected", "confirmed"].includes(incident.status);
  const unsaved = draft.trim() !== (incident.approved_response || "").trim();

  return (
    <div>
      <Link to="/agent/admin/incidents" className="back-link"><ArrowLeft size={16} /> Incidents</Link>
      <div className="page-heading">
        <div>
          <h1 className="incident-title">{incident.title} <IncidentStatusPill status={incident.status} /></h1>
          <p className="muted">
            {incident.incident_id} · {productLabel(incident.category)} · {incident.ticket_count} tickets
            from {incident.customers} customers · detected {formatDateTime(incident.detected_at)}
          </p>
        </div>
        <div className="button-row">
          {incident.status === "suspected" && (
            <>
              <button className="btn btn-danger" onClick={() => setDialog("confirm")}><CheckCircle2 size={16} /> Confirm</button>
              <button className="btn btn-outline" onClick={() => setDialog("dismiss")}><CircleSlash size={16} /> Dismiss</button>
            </>
          )}
          {incident.status === "confirmed" && (
            <button className="btn btn-primary" onClick={() => setDialog("resolve")}><Wrench size={16} /> Mark resolved</button>
          )}
        </div>
      </div>

      {incident.status === "suspected" && (
        <div className="notice notice-info" role="note">
          <ShieldCheck size={16} aria-hidden="true" /> Suspected by the similarity rules: please review
          the tickets below. Nothing is shown to customers until you confirm it.
        </div>
      )}
      {notice && <div className="notice" role="status">{notice}</div>}
      <ErrorBanner error={error} />

      <div className="analytics-grid">
        <section className="card">
          <h2 className="card-title"><Bot size={18} aria-hidden="true" /> AI summary</h2>
          <p>{incident.description}</p>
          <h3 className="small muted">Common complaints</h3>
          <p>{incident.common_complaints}</p>
          <p className="muted small">
            Written by the AI from the redacted tickets. The AI never decides whether this is a
            real incident.
          </p>
        </section>

        <section className="card">
          <h2 className="card-title"><Megaphone size={18} aria-hidden="true" /> Update for customers</h2>
          <p className="muted small">
            Starts from the AI&apos;s draft: edit it, then approve. Only the approved text is ever
            shown, and only once the incident is confirmed: in affected customers&apos;
            notifications and in Penny&apos;s answers.
          </p>
          <textarea className="incident-update" rows={5} maxLength={1000} value={draft}
            disabled={!open} onChange={(e) => setDraft(e.target.value)} />
          <div className="incident-update-foot">
            {incident.approved_response ? (
              <span className="small">
                <CheckCircle2 size={14} aria-hidden="true" /> Approved by {incident.response_approved_by}
                {" "}· {formatDateTime(incident.response_approved_at)}
                {incident.status === "suspected" && " · shown once confirmed"}
              </span>
            ) : <span className="small flag-warning">Not approved yet</span>}
            {open && (
              <button className="btn btn-primary btn-small" disabled={busy || draft.trim().length < 20 || !unsaved}
                onClick={() => run("/response", { method: "PUT", body: { approved_response: draft } },
                  incident.status === "confirmed"
                    ? "Update approved and sent to affected customers."
                    : "Update approved. It will be shown once the incident is confirmed.")}>
                Approve update
              </button>
            )}
          </div>
          {incident.approved_response !== null && unsaved && open && (
            <p className="small muted">You have changes that are not approved yet.</p>
          )}
        </section>
      </div>

      <section className="card">
        <div className="card-heading">
          <h2 className="card-title"><Ticket size={18} aria-hidden="true" /> Linked tickets ({incident.tickets.length})</h2>
          {open && (
            <form className="link-ticket" onSubmit={(e) => {
              e.preventDefault();
              run("/tickets", { method: "POST", body: { ticket_id: linkId } }, `${linkId.toUpperCase()} linked.`);
              setLinkId("");
            }}>
              <input value={linkId} placeholder="VLT-2026-…" onChange={(e) => setLinkId(e.target.value)} />
              <button className="btn btn-outline btn-small" disabled={!linkId.trim() || busy}><Link2 size={14} /> Link ticket</button>
            </form>
          )}
        </div>
        <table className="queue-table admin-table">
          <thead><tr><th>Ticket</th><th>Customer</th><th>Subject</th><th>Status</th><th>Similarity</th><th>Linked</th><th aria-label="Actions" /></tr></thead>
          <tbody>
            {incident.tickets.map((t) => (
              <tr key={t.ticket_id}>
                <td><Link className="ticket-link" to={`/agent/tickets/${t.ticket_id}`}>{t.ticket_id}</Link></td>
                <td>{t.customer_name}</td>
                <td>{t.subject}</td>
                <td><StatusPill label={t.status_label} /></td>
                <td>{t.similarity != null ? t.similarity.toFixed(2) : "—"}</td>
                <td className="small">{t.linked_by === "system" ? "Automatically" : `By ${t.linked_by}`}</td>
                <td className="admin-actions">
                  {open && (
                    <button className="icon-button" title="Unlink" aria-label={`Unlink ${t.ticket_id}`} disabled={busy}
                      onClick={() => run(`/tickets/${t.ticket_id}`, { method: "DELETE" }, `${t.ticket_id} unlinked.`)}>
                      <Unlink size={16} />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted small">
          Linking does not change a customer&apos;s ticket. To answer every linked ticket with one
          reply, open the <Link to={`/agent/incident-groups/${incident.incident_id}`}>incident group</Link>.
        </p>
      </section>

      <section className="card">
        <h2 className="card-title"><History size={18} aria-hidden="true" /> History</h2>
        <ul className="incident-history">
          {incident.history.map((h, index) => (
            <li key={index}>
              <span className="small nowrap muted">{formatDateTime(h.created_at)}</span>
              <strong>{AUDIT_LABEL[h.action] || h.action}</strong>
              <span className="small">{h.actor_code === "system" ? "System" : h.actor_code}</span>
              <span className="small muted">{historyText(h)}</span>
            </li>
          ))}
        </ul>
      </section>

      {dialog && (
        <ActionDialog action={dialog} busy={busy} onClose={() => setDialog(null)}
          onConfirm={(note) => run(`/${dialog}`, { method: "POST", body: { note: note || null } },
            { confirm: "Incident confirmed.", dismiss: "Incident dismissed.", resolve: "Incident resolved. Affected customers have been told." }[dialog])} />
      )}
    </div>
  );
}