import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  CircleX,
  Lightbulb,
  MessageSquarePlus,
  PencilLine,
  RefreshCw,
  Send,
  Upload,
  UserCheck,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client.js";
import IncidentBadge from "../../components/IncidentBadge.jsx";
import { useAuth } from "../../auth/AuthContext.jsx";
import {
  ErrorBanner,
  PageLoader,
  PriorityBadge,
  Spinner,
  StatusPill,
} from "../../components/ui.jsx";
import {
  EscalateDialog,
  FeedbackDialog,
  KbSuggestDialog,
  RejectDialog,
  RequestInfoDialog,
} from "./review/ActionDialogs.jsx";
import AnalysisTab from "./review/AnalysisTab.jsx";
import { AttachmentsTab, AuditTab, CustomerTab, TraceTab } from "./review/OtherTabs.jsx";

const TABS = [
  ["analysis", "AI Analysis"],
  ["customer", "Customer Details"],
  ["attachments", "Attachments"],
  ["audit", "History & Audit"],
  ["trace", "Trace"],
];

/** The review screen: everything the AI did, and the human decision on it. */
export default function TicketReview() {
  const { ticketId } = useParams();
  const [ticket, setTicket] = useState(null);
  const [reply, setReply] = useState("");
  const [tab, setTab] = useState("analysis");
  const [dialog, setDialog] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0); // bump to reload the audit and trace tabs
  const [staff, setStaff] = useState([]);
  const { user } = useAuth();
  const manager = ["lead", "admin"].includes(user?.role);

  const show = useCallback((data) => {
    setTicket(data);
    setReply(data.final_reply || data.draft_reply || "");
  }, []);

  useEffect(() => {
    api(`/agent/tickets/${ticketId}`).then(show).catch(setError);
  }, [ticketId, show]);

  // Leads and admins can (re)assign tickets, so they need the staff list.
  useEffect(() => {
    if (manager) api("/agent/staff").then(setStaff).catch(() => setStaff([]));
  }, [manager]);

  function assign(agentCode, message) {
    return simple(`/agent/tickets/${ticketId}/assign`, message, { agent_code: agentCode || null });
  }

  async function act(body, message) {
    const updated = await api(`/agent/tickets/${ticketId}/actions`, { method: "POST", body });
    show(updated);
    setNotice(message);
    setVersion((v) => v + 1);
  }

  async function approve() {
    setBusy(true);
    setError(null);
    try {
      await act({ action: "approve", final_reply: reply }, "Approved: the customer can now see this reply.");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function simple(path, message, body) {
    setBusy(true);
    setError(null);
    try {
      const result = await api(path, { method: "POST", body });
      if (result?.ticket_id) show(result);
      setNotice(message);
      setVersion((v) => v + 1);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (!ticket && error) return <ErrorBanner error={error} />;
  if (!ticket) return <PageLoader />;

  const can = (action) => ticket.allowed_actions.includes(action);
  const canRedraft =
    ticket.can_act && ["manual_triage", "reopened"].includes(ticket.status);
  // For an escalated ticket, only members of its specialist queue can be assigned.
  const assignable = staff.filter(
    (person) =>
      ticket.status !== "escalated" ||
      ["lead", "admin"].includes(person.role) ||
      person.queues.includes(ticket.specialist_queue),
  );
  const editable = can("approve");
  const close = () => setDialog(null);

  return (
    <div className="review">
      <Link to="/agent/queue" className="back-link"><ArrowLeft size={18} /> Ticket Queue</Link>
      <div className="page-heading">
        <div className="review-title">
          <h1>Ticket: {ticket.ticket_id}</h1>
          <PriorityBadge priority={ticket.priority} />
          <StatusPill label={ticket.status_label} />
        </div>
      </div>

      <div className="ownership-bar">
        <span>
          <UserCheck size={16} aria-hidden="true" /> Assigned to:{" "}
          <strong>{ticket.assigned_agent_name || "Unassigned"}</strong>
        </span>
        {ticket.specialist_queue_label && (
          <span><Users size={16} aria-hidden="true" /> Team: <strong>{ticket.specialist_queue_label}</strong></span>
        )}
        {ticket.reopen_count > 0 && (
          <span className="pill pill-warning">Reopened {ticket.reopen_count}×</span>
        )}
        <span className="action-spacer" />
        {ticket.can_claim && !manager && (
          <button className="btn btn-outline btn-small" disabled={busy}
            onClick={() => assign(user.user_id, "You are now working on this ticket.")}>
            <UserCheck size={16} /> Take this ticket
          </button>
        )}
        {manager && ticket.status !== "closed" && (
          <label className="assign-select">
            <span className="muted small">Assign to</span>
            <select value={ticket.assigned_agent_code || ""} disabled={busy}
              onChange={(e) => assign(e.target.value, "Ticket assignment updated.")}>
              <option value="">Unassigned</option>
              {assignable.map((person) => (
                <option key={person.agent_code} value={person.agent_code}>
                  {person.display_name}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      {!ticket.can_act && ticket.status !== "closed" && (
        <div className="notice notice-info" role="status">
          View only:{" "}
          {ticket.assigned_agent_name
            ? `this ticket is assigned to ${ticket.assigned_agent_name}.`
            : `only the ${ticket.specialist_queue_label} team can work on this escalated ticket.`}
        </div>
      )}
      {ticket.incident && (
        <div className={`incident-notice incident-notice-${ticket.incident.status}`} role="note">
          <IncidentBadge incidentId={ticket.incident.incident_id} status={ticket.incident.status} />
          <div>
            <strong>Part of an incident: {ticket.incident.title}</strong>
            <p className="small">
              <Link to={`/agent/incident-groups/${ticket.incident.incident_id}`}>
                Answer every ticket in this incident with one reply
              </Link>
            </p>
            {ticket.incident.status === "confirmed" && ticket.incident.approved_response ? (
              <p className="small">Approved update you can share: “{ticket.incident.approved_response}”</p>
            ) : ticket.incident.status === "suspected" ? (
              <p className="small muted">Suspected only: not confirmed yet, so do not tell the customer it is an outage.</p>
            ) : null}
          </div>
        </div>
      )}
      {notice && <div className="notice" role="status"><Check size={16} /> {notice}</div>}
      <ErrorBanner error={error} />

      <div className="tabs" role="tablist">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key}
            className={`tab${tab === key ? " active" : ""}`} onClick={() => setTab(key)}>
            {label}
            {key === "attachments" && ticket.attachments.length > 0 && ` (${ticket.attachments.length})`}
          </button>
        ))}
      </div>

      {tab === "analysis" && <AnalysisTab ticket={ticket} />}
      {tab === "customer" && <CustomerTab ticket={ticket} />}
      {tab === "attachments" && <AttachmentsTab ticket={ticket} />}
      {tab === "audit" && <AuditTab key={version} ticketId={ticket.ticket_id} />}
      {tab === "trace" && <TraceTab key={version} ticketId={ticket.ticket_id} />}

      <section className="card draft-card">
        <div className="card-heading">
          <h2 className="card-title">
            <PencilLine size={18} aria-hidden="true" />
            {ticket.final_reply ? "Reply sent to the customer" : "AI Draft Response (Editable)"}
          </h2>
          {!ticket.final_reply && (
            <span className="pill pill-waiting">
              {ticket.draft_type === "safe_ack" ? "Safe acknowledgement" : "AI draft"}: requires review
            </span>
          )}
        </div>
        <textarea className="draft-editor" value={reply} rows={9}
          onChange={(e) => setReply(e.target.value)} readOnly={!editable}
          aria-label="Reply to the customer" />
        {ticket.latest_run && (
          <div className="mono small muted">
            Run ID {ticket.latest_run.run_id} · Trace ID {ticket.latest_run.trace_id} ·{" "}
            {ticket.latest_run.model_id} · {ticket.latest_run.prompt_version}
          </div>
        )}

        <div className="action-bar">
          {can("approve") && (
            <button className="btn btn-success" onClick={approve} disabled={busy || reply.trim().length < 10}>
              {busy ? <Spinner label="Sending" /> : <><Send size={18} /> Approve &amp; Send</>}
            </button>
          )}
          {can("reject") && (
            <button className="btn btn-danger-outline" onClick={() => setDialog("reject")} disabled={busy}>
              <CircleX size={18} /> Reject
            </button>
          )}
          {can("escalate") && (
            <button className="btn btn-outline" onClick={() => setDialog("escalate")} disabled={busy}>
              <ArrowUpRight size={18} /> Escalate
            </button>
          )}
          {can("request_info") && (
            <button className="btn btn-outline" onClick={() => setDialog("info")} disabled={busy}>
              <Upload size={18} /> Request Info
            </button>
          )}
          {canRedraft && (
            <button className="btn btn-outline" disabled={busy}
              onClick={() => simple(`/agent/tickets/${ticketId}/redraft`, "The AI prepared a new draft.")}>
              <RefreshCw size={18} /> Redraft
            </button>
          )}
          {can("close") && (
            <button className="btn btn-outline" disabled={busy}
              onClick={() => act({ action: "close" }, "Ticket closed.").catch(setError)}>
              <Check size={18} /> Close
            </button>
          )}
          <span className="action-spacer" />
          <button className="btn btn-outline" onClick={() => setDialog("feedback")} disabled={busy}>
            <MessageSquarePlus size={18} /> Add Feedback
          </button>
          <button className="btn btn-outline" onClick={() => setDialog("kb")} disabled={busy}>
            <Lightbulb size={18} /> Suggest for KB
          </button>
        </div>
      </section>

      {dialog === "reject" && (
        <RejectDialog onClose={close} onSubmit={(body) => act(body, "Ticket rejected.")} />
      )}
      {dialog === "escalate" && (
        <EscalateDialog current={ticket.priority} suggestedQueue={ticket.suggested_queue}
          onClose={close}
          onSubmit={(body) => act(body, "Ticket escalated to the specialist team.")} />
      )}
      {dialog === "info" && (
        <RequestInfoDialog onClose={close}
          onSubmit={(body) => act(body, "Request sent: the customer now sees 'Action Required'.")} />
      )}
      {dialog === "feedback" && (
        <FeedbackDialog onClose={close}
          onSubmit={async (body) => {
            await api(`/agent/tickets/${ticketId}/feedback`, { method: "POST", body });
            setNotice("Thanks: your feedback on the AI was saved.");
          }} />
      )}
      {dialog === "kb" && (
        <KbSuggestDialog initial={reply} onClose={close}
          onSubmit={async (text) => {
            await api(`/agent/tickets/${ticketId}/kb-suggestions`, {
              method: "POST",
              body: { proposed_text: text },
            });
            setNotice("Suggestion sent: an administrator will review it.");
            setVersion((v) => v + 1);
          }} />
      )}
    </div>
  );
}