import { ArrowLeft, Bot, CheckCircle2, Layers, Megaphone, Send, ShieldCheck, Ticket, Users } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import {
  ErrorBanner,
  PageLoader,
  PriorityBadge,
  Spinner,
  StatusPill,
  formatDateTime,
} from "../../components/ui.jsx";
import { productLabel } from "../../constants.js";
import { IncidentStatusPill } from "../admin/Incidents.jsx";

/** One incident group: every linked ticket, and ONE reply approved once and sent to all. */
export default function IncidentGroup() {
  const { incidentId } = useParams();
  const [group, setGroup] = useState(null);
  const [reply, setReply] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  const show = useCallback((data) => {
    setGroup(data);
    setReply((current) => current || data.bulk_reply || data.suggested_response);
  }, []);

  const load = useCallback(() => {
    api(`/agent/incident-groups/${incidentId}`).then(show).catch(setError);
  }, [incidentId, show]);

  useEffect(load, [load]);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const data = await api(`/agent/incident-groups/${incidentId}/reply`, {
        method: "POST",
        body: { reply, ticket_ids: group.tickets.map((t) => t.ticket_id) },
      });
      setResult(data);
      setGroup(data.group);
      setConfirming(false);
    } catch (err) {
      setError(err);
      setConfirming(false);
      load(); // show what changed meanwhile (e.g. someone else already sent it)
    } finally {
      setBusy(false);
    }
  }

  async function confirmIncident() {
    setBusy(true);
    setError(null);
    try {
      await api(`/admin/incidents/${incidentId}/confirm`, { method: "POST", body: { note: null } });
      load();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (error && !group) return <ErrorBanner error={error} />;
  if (!group) return <PageLoader />;

  const receiving = group.tickets.filter((t) => t.will_receive_reply);
  const customers = new Set(receiving.map((t) => t.customer_name)).size;
  const answered = group.tickets.filter((t) => t.replied_at).length;
  const tooShort = reply.trim().length < 20;

  return (
    <div>
      <Link to="/agent/incident-groups" className="back-link"><ArrowLeft size={16} /> Incident Groups</Link>
      <div className="page-heading">
        <div>
          <h1 className="incident-title">
            <Layers size={24} aria-hidden="true" /> {group.title} <IncidentStatusPill status={group.status} />
          </h1>
          <p className="muted">
            {group.incident_id} &middot; {productLabel(group.category)} &middot; {group.tickets.length} tickets
            from {group.customers} customers &middot; detected {formatDateTime(group.detected_at)}
          </p>
        </div>
        {group.can_manage && group.status === "suspected" && (
          <button className="btn btn-danger" disabled={busy} onClick={confirmIncident}>
            <CheckCircle2 size={16} /> Confirm incident
          </button>
        )}
      </div>

      {group.blocked_reason && (
        <div className="notice notice-info" role="note">
          <ShieldCheck size={16} aria-hidden="true" /> {group.blocked_reason}
        </div>
      )}
      {result && (
        <div className="notice" role="status">
          <CheckCircle2 size={16} aria-hidden="true" /> Reply sent to {result.sent} ticket
          {result.sent === 1 ? "" : "s"} ({result.customers} customer{result.customers === 1 ? "" : "s"}).
          Each ticket is now Resolved, and each customer was emailed and notified.
          {result.skipped.length > 0 && ` ${result.skipped.length} skipped (see the reasons below).`}
        </div>
      )}
      <ErrorBanner error={error} />

      <div className="group-stats">
        <div className="card"><Users size={20} aria-hidden="true" /><strong>{group.customers}</strong><span>Affected customers</span></div>
        <div className="card"><Ticket size={20} aria-hidden="true" /><strong>{group.tickets.length}</strong><span>Tickets in the group</span></div>
        <div className="card group-stat-wait"><Send size={20} aria-hidden="true" /><strong>{receiving.length}</strong><span>Will receive the reply</span></div>
        <div className="card group-stat-done"><CheckCircle2 size={20} aria-hidden="true" /><strong>{answered}</strong><span>Already answered</span></div>
      </div>

      <div className="analytics-grid">
        <section className="card">
          <h2 className="card-title"><Bot size={18} aria-hidden="true" /> Common issue</h2>
          <p>{group.description}</p>
          <h3 className="small muted">What customers report</h3>
          <p>{group.common_complaints}</p>
          {group.approved_response && (
            <>
              <h3 className="small muted">Service update customers were notified with</h3>
              <p className="small">{group.approved_response}</p>
            </>
          )}
        </section>

        <section className="card group-reply">
          <h2 className="card-title"><Megaphone size={18} aria-hidden="true" /> One reply for the whole group</h2>
          <p className="muted small">
            Drafted by the AI from the customers&apos; reports. Review and edit it once: it is
            sent as the reply on every ticket marked below, and each ticket becomes Resolved.
          </p>
          <textarea className="incident-update" rows={7} maxLength={4000} value={reply}
            disabled={!group.can_send || busy} onChange={(e) => setReply(e.target.value)} />
          <div className="incident-update-foot">
            {group.bulk_reply_at ? (
              <span className="small">
                <CheckCircle2 size={14} aria-hidden="true" /> Last sent by {group.bulk_reply_by}
                {" "}&middot; {formatDateTime(group.bulk_reply_at)}
              </span>
            ) : <span className="small muted">Not sent yet</span>}
            <button className="btn btn-primary" disabled={!group.can_send || busy || tooShort}
              onClick={() => setConfirming(true)}>
              <Send size={16} />
              {receiving.length > 0
                ? ` Approve & send to ${receiving.length} ticket${receiving.length === 1 ? "" : "s"}`
                : " Nothing waiting for a reply"}
            </button>
          </div>
          {tooShort && group.can_send && <p className="small flag-warning">The reply needs at least 20 characters.</p>}
        </section>
      </div>

      <section className="card">
        <h2 className="card-title"><Ticket size={18} aria-hidden="true" /> Tickets in this group ({group.tickets.length})</h2>
        <div className="table-wrap">
          <table className="queue-table admin-table">
            <thead>
              <tr><th>Ticket</th><th>Customer</th><th>Subject</th><th>Priority</th><th>Status</th><th>Group reply</th></tr>
            </thead>
            <tbody>
              {group.tickets.map((t) => (
                <tr key={t.ticket_id}>
                  <td><Link className="ticket-link" to={`/agent/tickets/${t.ticket_id}`}>{t.ticket_id}</Link></td>
                  <td>{t.customer_name}</td>
                  <td>{t.subject}</td>
                  <td><PriorityBadge priority={t.priority} /></td>
                  <td><StatusPill label={t.status_label} /></td>
                  <td className="small">
                    {t.replied_at ? (
                      <span className="group-done">Sent {formatDateTime(t.replied_at)}</span>
                    ) : t.will_receive_reply ? (
                      <span className="group-awaiting">Will receive it</span>
                    ) : (
                      <span className="muted">{t.reason || "Not yet: incident not confirmed"}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small">
          Only these tickets can receive the reply. A ticket linked to the incident later waits
          for the next send, so nobody is answered with text you have not seen.
        </p>
      </section>

      {confirming && (
        <Modal title="Send this reply to the whole group?" icon={Send} busy={busy}
          onClose={() => setConfirming(false)}
          subtitle={`${receiving.length} ticket${receiving.length === 1 ? "" : "s"} from ${customers} customer${customers === 1 ? "" : "s"} will get this exact reply and become Resolved. Each customer is emailed and notified once.`}>
          <blockquote className="group-quote">{reply}</blockquote>
          <div className="button-row">
            <button className="btn btn-primary" disabled={busy} onClick={send}>
              {busy ? <Spinner label="Sending" /> : <><Send size={16} /> Approve &amp; send</>}
            </button>
            <button type="button" className="btn btn-outline" disabled={busy}
              onClick={() => setConfirming(false)}>Cancel</button>
          </div>
        </Modal>
      )}
    </div>
  );
}