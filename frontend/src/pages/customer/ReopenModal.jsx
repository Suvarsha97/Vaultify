import { RotateCcw } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import { ErrorBanner, Spinner } from "../../components/ui.jsx";

/** "No, reopen ticket": the customer explains what is still wrong (10–500 characters). */
export default function ReopenModal({ ticketId, onClose, onReopened }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const updated = await api(`/tickets/${ticketId}/reopen`, {
        method: "POST",
        body: { reason: reason.trim() },
      });
      onReopened(updated);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Modal title="Reopen this ticket" icon={RotateCcw} onClose={onClose} busy={busy}
      subtitle="Tell us what is still not right. The agent who handled it will look again.">
      <form className="modal-form" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <label className="field">
          <span className="field-label">What is still not resolved? *</span>
          <span className="field-box field-box-area">
            <textarea required minLength={10} maxLength={500} rows={4} value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="For example: the refund has still not reached my account." />
          </span>
          <span className="field-counter">{reason.length} / 500</span>
        </label>
        <p className="muted small">
          For your safety, never share your card number, OTP, PIN or password.
        </p>
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy || reason.trim().length < 10}>
            {busy ? <Spinner label="Reopening" /> : "Reopen ticket"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}