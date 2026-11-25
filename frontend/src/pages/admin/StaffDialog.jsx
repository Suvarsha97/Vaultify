import { UserPlus, UserCog } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import { ErrorBanner, Spinner } from "../../components/ui.jsx";
import { SPECIALIST_QUEUES, isAllowedEmail } from "../../constants.js";

const ROLES = [
  ["agent", "Agent: works on tickets"],
  ["lead", "Lead: also assigns any ticket"],
  ["admin", "Admin: also manages staff and sees the audit and security logs"],
];

/** Add a staff member (they get an email to choose a password), or edit one. */
export default function StaffDialog({ person, isMe, onClose, onSaved }) {
  const editing = Boolean(person);
  const [form, setForm] = useState({
    display_name: person?.display_name || "",
    email: person?.email || "",
    role: person?.role || "agent",
    queues: person?.queues || [],
    phone: person?.phone || "",
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  function toggleQueue(key) {
    setForm((f) => ({
      ...f,
      queues: f.queues.includes(key) ? f.queues.filter((q) => q !== key) : [...f.queues, key],
    }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!editing && !isAllowedEmail(form.email)) {
      setError(new Error("Please use a Gmail address (…@gmail.com)."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const saved = editing
        ? await api(`/admin/staff/${person.agent_code}`, {
            method: "PATCH",
            body: {
              display_name: form.display_name,
              queues: form.queues,
              phone: form.phone,
              ...(isMe ? {} : { role: form.role }),
            },
          })
        : await api("/admin/staff", { method: "POST", body: form });
      onSaved(saved, editing);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Modal title={editing ? `Edit ${person.display_name}` : "Add a staff member"}
      icon={editing ? UserCog : UserPlus} onClose={onClose} busy={busy}
      subtitle={editing
        ? "Changing the role signs this person out, so the new rights apply at once."
        : "They receive an email with a link to choose their own password (valid 24 hours)."}>
      <form className="modal-form" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <label className="field">
          <span className="field-label">Name *</span>
          <span className="field-box">
            <input required minLength={2} maxLength={120} value={form.display_name}
              onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
          </span>
        </label>
        <label className="field">
          <span className="field-label">Email *</span>
          <span className="field-box">
            <input type="email" required value={form.email} disabled={editing}
              placeholder="name@gmail.com"
              onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </span>
        </label>
        <label className="field">
          <span className="field-label">Work phone (optional)</span>
          <span className="field-box">
            <input inputMode="numeric" value={form.phone} placeholder="10-digit mobile number"
              onChange={(e) => setForm({ ...form, phone: e.target.value })} />
          </span>
        </label>
        <label className="field">
          <span className="field-label">Role</span>
          <span className="field-box">
            <select value={form.role} disabled={isMe}
              onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {ROLES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </span>
          {isMe && <span className="field-hint">You cannot change your own role.</span>}
        </label>
        <fieldset className="field">
          <legend className="field-label">Specialist teams (escalated tickets they can work on)</legend>
          <div className="checkbox-grid">
            {SPECIALIST_QUEUES.map(([key, label]) => (
              <label key={key} className="checkbox">
                <input type="checkbox" checked={form.queues.includes(key)}
                  onChange={() => toggleQueue(key)} />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy}>
            {busy ? <Spinner label="Saving" /> : editing ? "Save changes" : "Add and send invitation"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}