import { Lock, LockOpen } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import { ErrorBanner, Spinner } from "../../components/ui.jsx";

export const BLOCK_REASONS = [
  ["lost", "Lost"],
  ["stolen", "Stolen"],
  ["fraud_suspected", "Fraud suspected"],
  ["customer_request", "Customer request"],
  ["other", "Other"],
];
const SERIOUS = ["lost", "stolen", "fraud_suspected"];

function TicketSelect({ tickets, value, onChange, required }) {
  return (
    <label className="field">
      <span className="field-label">Linked ticket {required ? "*" : "(optional)"}</span>
      <span className="field-box">
        <select value={value} onChange={(e) => onChange(e.target.value)} required={required}>
          <option value="">{required ? "Choose this customer's ticket" : "No ticket"}</option>
          {tickets.map((t) => (
            <option key={t.ticket_id} value={t.ticket_id}>
              {t.ticket_id} · {t.subject} ({t.status_label})
            </option>
          ))}
        </select>
      </span>
    </label>
  );
}

/** Block a simulated card: a reason is required; a note and a linked ticket are optional. */
export function BlockCardDialog({ card, tickets, onClose, onDone }) {
  const [form, setForm] = useState({ reason: "lost", note: "", ticket_id: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = { reason: form.reason, note: form.note || null, ticket_id: form.ticket_id || null };
      onDone(await api(`/admin/cards/${card.card_id}/block`, { method: "POST", body }));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Modal title={`Block ${card.name}`} icon={Lock} onClose={onClose} busy={busy}
      subtitle="The customer is emailed. Simulated card: no real card network is contacted.">
      <form className="modal-form" onSubmit={submit}>
        <ErrorBanner error={error} />
        <label className="field">
          <span className="field-label">Reason *</span>
          <span className="field-box">
            <select value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })}>
              {BLOCK_REASONS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </span>
          {SERIOUS.includes(form.reason) && (
            <span className="field-hint">
              Cards blocked for this reason can only be unblocked after the linked ticket is resolved.
            </span>
          )}
        </label>
        <TicketSelect tickets={tickets} value={form.ticket_id}
          onChange={(ticket_id) => setForm({ ...form, ticket_id })} />
        <label className="field">
          <span className="field-label">Note (optional)</span>
          <span className="field-box field-box-area">
            <textarea rows={3} maxLength={500} value={form.note}
              onChange={(e) => setForm({ ...form, note: e.target.value })} />
          </span>
        </label>
        <div className="button-row">
          <button className="btn btn-danger" disabled={busy}>
            {busy ? <Spinner label="Blocking" /> : "Block card"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>Cancel</button>
        </div>
      </form>
    </Modal>
  );
}

/** Unblock: a linked ticket, a note, and the admin's own password again (verification). */
export function UnblockCardDialog({ card, tickets, onClose, onDone }) {
  const [form, setForm] = useState({ ticket_id: "", note: "", admin_password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onDone(await api(`/admin/cards/${card.card_id}/unblock`, { method: "POST", body: form }));
    } catch (err) {
      setError(err);
      setBusy(false);
      setForm((f) => ({ ...f, admin_password: "" }));
    }
  }

  return (
    <Modal title={`Unblock ${card.name}`} icon={LockOpen} onClose={onClose} busy={busy}
      subtitle="Confirm it is really you: enter your own staff password. The customer is emailed.">
      <form className="modal-form" onSubmit={submit}>
        <ErrorBanner error={error} />
        {SERIOUS.includes(card.blocked_reason) && (
          <p className="notice notice-info">
            Blocked as {card.blocked_reason.replace("_", " ")}: the linked ticket must be resolved or
            closed first.
          </p>
        )}
        <TicketSelect tickets={tickets} value={form.ticket_id} required
          onChange={(ticket_id) => setForm({ ...form, ticket_id })} />
        <label className="field">
          <span className="field-label">Note * (what was verified)</span>
          <span className="field-box field-box-area">
            <textarea rows={3} required minLength={10} maxLength={500} value={form.note}
              placeholder="For example: customer confirmed the card is back with them."
              onChange={(e) => setForm({ ...form, note: e.target.value })} />
          </span>
        </label>
        <label className="field">
          <span className="field-label">Your password *</span>
          <span className="field-box">
            <input type="password" required autoComplete="current-password" value={form.admin_password}
              onChange={(e) => setForm({ ...form, admin_password: e.target.value })} />
          </span>
        </label>
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy || form.note.trim().length < 10}>
            {busy ? <Spinner label="Unblocking" /> : "Unblock card"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>Cancel</button>
        </div>
      </form>
    </Modal>
  );
}