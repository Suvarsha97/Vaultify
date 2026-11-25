import {
  ArrowLeft,
  CalendarDays,
  CircleAlert,
  CircleCheck,
  FileText,
  MessageSquareText,
  Paperclip,
  RotateCcw,
  Tag,
  ThumbsUp,
  Upload,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, openProtectedFile } from "../../api/client.js";
import { ErrorBanner, PageLoader, StatusPill, formatDateTime } from "../../components/ui.jsx";
import { productLabel, sizeLabel } from "../../constants.js";
import ProvideInfoModal from "./ProvideInfoModal.jsx";
import ReopenModal from "./ReopenModal.jsx";
import { ScanBadge } from "../agent/review/OtherTabs.jsx";

/** One ticket, as the customer sees it: details, any request from the agent, and the reply. */
export default function TicketDetail() {
  const { ticketId } = useParams();
  const [ticket, setTicket] = useState(null);
  const [error, setError] = useState(null);
  const [tab, setTab] = useState("details");
  const [showUpload, setShowUpload] = useState(false);
  const [fileError, setFileError] = useState(null);
  const [showReopen, setShowReopen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);

  async function confirmSolved() {
    setBusy(true);
    setActionError(null);
    try {
      setTicket(await api(`/tickets/${ticketId}/confirm`, { method: "POST" }));
    } catch (err) {
      setActionError(err);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    api(`/tickets/${ticketId}`)
      .then((data) => {
        setTicket(data);
        if (data.response) setTab("response"); // resolved tickets open on the reply
      })
      .catch(setError);
  }, [ticketId]);

  async function download(attachment) {
    setFileError(null);
    try {
      await openProtectedFile(`/tickets/${ticketId}/attachments/${attachment.attachment_id}`);
    } catch (err) {
      setFileError(err);
    }
  }

  if (error) {
    return (
      <div>
        <Link to="/my-tickets" className="back-link"><ArrowLeft size={18} /> My Tickets</Link>
        <ErrorBanner error={error} />
      </div>
    );
  }
  if (!ticket) return <PageLoader />;

  return (
    <div className="ticket-detail">
      <Link to="/my-tickets" className="back-link"><ArrowLeft size={18} /> My Tickets</Link>
      <div className="page-heading">
        <h1>Ticket: {ticket.ticket_id}</h1>
        <StatusPill label={ticket.status_label} />
      </div>

      {ticket.action_required && (
        <div className="request-banner">
          <CircleAlert size={22} aria-hidden="true" />
          <div className="request-banner-text">
            <strong>Additional Information Requested</strong>
            <p>{ticket.agent_message}</p>
          </div>
          <button className="btn btn-primary" onClick={() => setShowUpload(true)}>
            <Upload size={18} aria-hidden="true" /> Provide Information
          </button>
        </div>
      )}

      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "details"}
          className={`tab${tab === "details" ? " active" : ""}`} onClick={() => setTab("details")}>
          Details
        </button>
        <button role="tab" aria-selected={tab === "response"}
          className={`tab${tab === "response" ? " active" : ""}`} onClick={() => setTab("response")}>
          Response
        </button>
      </div>

      {tab === "details" ? (
        <div className="card">
          <dl className="detail-list">
            <div><dt><Tag size={16} /> Subject</dt><dd>{ticket.subject}</dd></div>
            <div><dt><FileText size={16} /> Product</dt><dd>{productLabel(ticket.product)}</dd></div>
            <div>
              <dt><CalendarDays size={16} /> Submitted On</dt>
              <dd>{formatDateTime(ticket.created_at)}</dd>
            </div>
            <div><dt>Current Status</dt><dd><StatusPill label={ticket.status_label} /></dd></div>
            <div>
              <dt><MessageSquareText size={16} /> Your Message</dt>
              <dd className="pre-wrap">{ticket.description}</dd>
            </div>
            {ticket.customer_note && (
              <div><dt>Information You Sent</dt><dd className="pre-wrap">{ticket.customer_note}</dd></div>
            )}
            {ticket.attachments.length > 0 && (
              <div>
                <dt><Paperclip size={16} /> Attachments</dt>
                <dd>
                  <ErrorBanner error={fileError} />
                  <ul className="attachment-list">
                    {ticket.attachments.map((a) => (
                      <li key={a.attachment_id}>
                        {a.scan_status === "infected" ? (
                          <span>{a.file_name}</span>
                        ) : (
                          <button className="link-button" onClick={() => download(a)}>
                            {a.file_name}
                          </button>
                        )}
                        <ScanBadge status={a.scan_status} />
                        <span className="muted small">{sizeLabel(a.size_bytes)}</span>
                      </li>
                    ))}
                  </ul>
                </dd>
              </div>
            )}
          </dl>
          <p className="muted small privacy-note">
            For your safety, card numbers, OTPs and other personal details are hidden.
          </p>
        </div>
      ) : (
        <div className="card">
          {ticket.response ? (
            <div className="response-box">
              <h2><CircleCheck size={20} aria-hidden="true" /> Response from Vaultify</h2>
              <p className="pre-wrap">{ticket.response}</p>
              {ticket.status_label === "Reopened" && (
                <p className="notice notice-info">
                  You reopened this ticket. Our team is looking at it again.
                </p>
              )}
              {(ticket.can_confirm || ticket.can_reopen) && (
                <div className="resolution-actions">
                  <ErrorBanner error={actionError} />
                  <p className="muted small">
                    Did this solve your issue?
                    {ticket.reopen_until &&
                      ` You can reopen this ticket until ${formatDateTime(ticket.reopen_until)}.`}
                  </p>
                  <div className="button-row">
                    {ticket.can_confirm && (
                      <button className="btn btn-success" onClick={confirmSolved} disabled={busy}>
                        <ThumbsUp size={18} /> Yes, this solved my issue
                      </button>
                    )}
                    {ticket.can_reopen && (
                      <button className="btn btn-outline" onClick={() => setShowReopen(true)}
                        disabled={busy}>
                        <RotateCcw size={18} /> No, reopen ticket
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <p className="muted">
              Our support team is working on your request. Their reply will appear here once it
              has been reviewed.
            </p>
          )}
        </div>
      )}

      {showReopen && (
        <ReopenModal ticketId={ticket.ticket_id} onClose={() => setShowReopen(false)}
          onReopened={(updated) => {
            setTicket(updated);
            setShowReopen(false);
          }} />
      )}
      {showUpload && (
        <ProvideInfoModal
          ticketId={ticket.ticket_id}
          onClose={() => setShowUpload(false)}
          onSubmitted={setTicket}
        />
      )}
    </div>
  );
}