import { CircleCheck, CircleX, Paperclip } from "lucide-react";
import { useEffect, useState } from "react";
import { api, openProtectedFile } from "../../../api/client.js";
import { EmptyState, ErrorBanner, Spinner, StatusPill, formatDateTime } from "../../../components/ui.jsx";
import { AUDIT_LABEL, productLabel, sizeLabel } from "../../../constants.js";

export function CustomerTab({ ticket }) {
  return (
    <div className="card">
      <dl className="detail-list">
        <div><dt>Customer</dt><dd>{ticket.customer_name}</dd></div>
        <div><dt>Email</dt><dd>{ticket.customer_email}</dd></div>
        <div><dt>Product</dt><dd>{productLabel(ticket.product)}</dd></div>
        <div><dt>Subject</dt><dd>{ticket.subject}</dd></div>
        <div><dt>Submitted</dt><dd>{formatDateTime(ticket.created_at)}</dd></div>
        <div><dt>Customer&apos;s message</dt><dd className="pre-wrap">{ticket.description}</dd></div>
        {ticket.info_request_message && (
          <div><dt>Our request</dt><dd className="pre-wrap">{ticket.info_request_message}</dd></div>
        )}
        {ticket.customer_note && (
          <div><dt>Customer&apos;s reply</dt><dd className="pre-wrap">{ticket.customer_note}</dd></div>
        )}
      </dl>
      <p className="muted small privacy-note">
        Personal data such as card numbers and OTPs was redacted before the AI or any agent saw it.
      </p>
      {ticket.customer_cards?.length > 0 && (
        <div className="card-panel">
          <h3 className="small muted">Customer&apos;s cards (simulated, read-only)</h3>
          <ul>
            {ticket.customer_cards.map((c) => (
              <li key={c.name}>
                <span>{c.name}</span>
                <StatusPill label={c.status[0].toUpperCase() + c.status.slice(1)} />
              </li>
            ))}
          </ul>
          <p className="muted small">Only an admin can block or unblock a card.</p>
        </div>
      )}
    </div>
  );
}

/** The malware-scan result next to each file. Only "Scanned" files can be opened. */
export function ScanBadge({ status }) {
  if (status === "clean") return <span className="scan-badge scan-clean">✓ Scanned</span>;
  if (status === "infected") return <span className="scan-badge scan-blocked">Blocked: threat found</span>;
  return <span className="scan-badge scan-pending">Security check pending</span>;
}

export function AttachmentsTab({ ticket }) {
  const [error, setError] = useState(null);
  if (ticket.attachments.length === 0) {
    return <div className="card"><EmptyState icon={Paperclip} title="No attachments" /></div>;
  }
  return (
    <div className="card">
      <ErrorBanner error={error} />
      <ul className="attachment-list">
        {ticket.attachments.map((a) => (
          <li key={a.attachment_id}>
            <Paperclip size={16} aria-hidden="true" />
            {a.scan_status === "infected" ? (
              <span>{a.file_name}</span>
            ) : (
              <button className="link-button" onClick={() =>
                openProtectedFile(`/tickets/${ticket.ticket_id}/attachments/${a.attachment_id}`)
                  .catch(setError)}>
                {a.file_name}
              </button>
            )}
            <ScanBadge status={a.scan_status} />
            <span className="muted small">
              {sizeLabel(a.size_bytes)} · {formatDateTime(a.uploaded_at)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function detailsText(details) {
  const parts = Object.entries(details || {})
    .filter(([key, value]) => value != null && key !== "run_id")
    .map(([key, value]) =>
      `${key.replaceAll("_", " ")}: ${typeof value === "object" ? JSON.stringify(value) : value}`,
    );
  return parts.join(" · ");
}

export function AuditTab({ ticketId }) {
  const [events, setEvents] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    api(`/agent/tickets/${ticketId}/audit`).then(setEvents).catch(setError);
  }, [ticketId]);

  if (error) return <ErrorBanner error={error} />;
  if (!events) return <Spinner />;
  return (
    <div className="card">
      <ol className="timeline">
        {events.map((e) => (
          <li key={e.audit_id}>
            <span className={`timeline-dot actor-${e.actor_type}`} aria-hidden="true" />
            <div>
              <strong>{AUDIT_LABEL[e.action] || e.action}</strong>
              <div className="muted small">
                {formatDateTime(e.created_at)} · {e.actor_type}
                {e.actor_code ? ` (${e.actor_code})` : ""}
              </div>
              {detailsText(e.details) && <div className="small">{detailsText(e.details)}</div>}
            </div>
          </li>
        ))}
      </ol>
      <p className="muted small privacy-note">This history is append-only: events are never edited or deleted.</p>
    </div>
  );
}

/** Each AI run for this ticket, with a bar per stage showing where the time went. */
export function TraceTab({ ticketId }) {
  const [runs, setRuns] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    api(`/agent/tickets/${ticketId}/trace`).then(setRuns).catch(setError);
  }, [ticketId]);

  if (error) return <ErrorBanner error={error} />;
  if (!runs) return <Spinner />;
  return [...runs].reverse().map((run) => <RunCard key={run.run_id} run={run} />);
}

export function RunCard({ run }) {
  const longest = Math.max(...run.trace_events.map((s) => s.duration_ms), 1);
  const ok = run.status === "success";
  return (
    <div className="card run-card">
      <div className="run-head">
        {ok ? <CircleCheck size={18} className="ok" /> : <CircleX size={18} className="bad" />}
        <strong>{run.run_type} run</strong>
        <span className={`pill ${ok ? "pill-success" : "pill-danger"}`}>
          {ok ? "success" : `failed: ${run.error_type}`}
        </span>
        <span className="muted small">{formatDateTime(run.created_at)}</span>
      </div>
      <dl className="run-meta">
        <div><dt>Latency</dt><dd>{run.latency_ms.toLocaleString()} ms</dd></div>
        <div><dt>Model</dt><dd>{run.model_id}</dd></div>
        <div><dt>Prompt</dt><dd>{run.prompt_version}</dd></div>
        <div><dt>Tokens</dt><dd>{run.tokens_in ?? "—"} in / {run.tokens_out ?? "—"} out</dd></div>
      </dl>
      <div className="mono small">Run ID {run.run_id} · Trace ID {run.trace_id}</div>
      <ul className="span-bars">
        {run.trace_events.map((span) => (
          <li key={`${span.span_name}-${span.started_at}`}>
            <span className="span-name">{span.span_name}</span>
            <span className="span-track">
              <span className={`span-bar${span.status === "error" ? " span-error" : ""}`}
                style={{ width: `${Math.max(2, (span.duration_ms / longest) * 100)}%` }} />
            </span>
            <span className="span-ms">
              {span.duration_ms.toLocaleString()} ms{span.error_category ? ` · ${span.error_category}` : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}