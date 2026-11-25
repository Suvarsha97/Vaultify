import { ArrowUpRight, CircleX, Lightbulb, MessageSquarePlus, Upload } from "lucide-react";
import { useState } from "react";
import Modal from "../../../components/Modal.jsx";
import { ErrorBanner, Spinner } from "../../../components/ui.jsx";
import { PRIORITIES, SPECIALIST_QUEUES } from "../../../constants.js";

/** A dialog with one text box (and optional extras) that submits to the API. */
function TextDialog({ title, subtitle, icon, label, initial = "", minLength = 3, maxLength = 1000,
  submitLabel, onSubmit, onClose, children, extra }) {
  const [text, setText] = useState(initial);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit(text.trim(), extra);
      onClose();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Modal title={title} subtitle={subtitle} icon={icon} onClose={onClose} busy={busy}>
      <form className="modal-form" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        {children}
        <label className="field">
          <span className="field-label">{label}</span>
          <span className="field-box field-box-area">
            <textarea required minLength={minLength} maxLength={maxLength} rows={4}
              value={text} onChange={(e) => setText(e.target.value)} />
          </span>
          <span className="field-counter">{text.length} / {maxLength}</span>
        </label>
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy}>
            {busy ? <Spinner label="Saving" /> : submitLabel}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function RejectDialog({ onSubmit, onClose }) {
  return (
    <TextDialog title="Reject the ticket"
      subtitle="The ticket becomes Rejected. The customer is emailed and reads your reason, so write it for them."
      icon={CircleX} label="Reason for the customer *" submitLabel="Reject ticket"
      maxLength={500} onClose={onClose}
      onSubmit={(reason) => onSubmit({ action: "reject", reason })} />
  );
}

export function EscalateDialog({ current, suggestedQueue, onSubmit, onClose }) {
  const [priority, setPriority] = useState(current);
  const [queue, setQueue] = useState(suggestedQueue || SPECIALIST_QUEUES[0][0]);
  return (
    <TextDialog title="Escalate ticket"
      subtitle="Send this ticket to a specialist team. Its members pick it up from their queue."
      icon={ArrowUpRight} label="Reason for escalating *" submitLabel="Escalate"
      maxLength={500} onClose={onClose} extra={{ priority, queue }}
      onSubmit={(reason, choice) =>
        onSubmit({
          action: "escalate",
          reason,
          queue: choice.queue,
          new_priority: choice.priority !== current ? choice.priority : undefined,
        })
      }>
      <label className="field">
        <span className="field-label">Specialist team</span>
        <span className="field-box">
          <select value={queue} onChange={(e) => setQueue(e.target.value)}>
            {SPECIALIST_QUEUES.map(([key, label]) => (
              <option key={key} value={key}>
                {label}{key === suggestedQueue ? " (suggested)" : ""}
              </option>
            ))}
          </select>
        </span>
      </label>
      <label className="field">
        <span className="field-label">Priority</span>
        <span className="field-box">
          <select value={priority} onChange={(e) => setPriority(e.target.value)}>
            {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </span>
        <span className="field-hint">Changing it is recorded in the audit trail with your reason.</span>
      </label>
    </TextDialog>
  );
}

export function RequestInfoDialog({ onSubmit, onClose }) {
  return (
    <TextDialog title="Request more information"
      subtitle="The customer sees this message with an upload button."
      icon={Upload} label="Message to the customer *" submitLabel="Send request"
      initial="Please share the transaction details and supporting proof (e.g. receipt, screenshot or video) for further verification."
      onClose={onClose}
      onSubmit={(message) => onSubmit({ action: "request_info", info_request_message: message })} />
  );
}

export function KbSuggestDialog({ initial, onSubmit, onClose }) {
  return (
    <TextDialog title="Suggest for knowledge base"
      subtitle="An administrator reviews suggestions before anything changes in the KB."
      icon={Lightbulb} label="Reusable, verified information *" submitLabel="Send suggestion"
      initial={initial} minLength={20} maxLength={2000} onClose={onClose}
      onSubmit={(text) => onSubmit(text)} />
  );
}

export function FeedbackDialog({ onSubmit, onClose }) {
  const [helpful, setHelpful] = useState(true);
  const [editLevel, setEditLevel] = useState("none");
  const [comment, setComment] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    try {
      await onSubmit({ helpful, edit_level: editLevel, comment: comment.trim() || null });
      onClose();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Modal title="Feedback on the AI" subtitle="Your rating feeds the observability dashboard."
      icon={MessageSquarePlus} onClose={onClose} busy={busy}>
      <form className="modal-form" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <fieldset className="choice-group">
          <legend className="field-label">Was the AI&apos;s work helpful?</legend>
          <label className="checkbox"><input type="radio" checked={helpful}
            onChange={() => setHelpful(true)} /> Yes</label>
          <label className="checkbox"><input type="radio" checked={!helpful}
            onChange={() => setHelpful(false)} /> No</label>
        </fieldset>
        <fieldset className="choice-group">
          <legend className="field-label">How much did you edit the draft?</legend>
          {[["none", "No edits"], ["minor", "Minor edits"], ["major", "Major edits"]].map(
            ([value, label]) => (
              <label key={value} className="checkbox">
                <input type="radio" checked={editLevel === value}
                  onChange={() => setEditLevel(value)} /> {label}
              </label>
            ),
          )}
        </fieldset>
        <label className="field">
          <span className="field-label">Comment (optional)</span>
          <span className="field-box field-box-area">
            <textarea maxLength={500} rows={3} value={comment}
              onChange={(e) => setComment(e.target.value)} />
          </span>
        </label>
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy}>
            {busy ? <Spinner label="Saving" /> : "Save feedback"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}