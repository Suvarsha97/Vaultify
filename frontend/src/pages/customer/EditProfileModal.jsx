import { Pencil } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import { ErrorBanner, Spinner } from "../../components/ui.jsx";

/** Edit mobile number and address. Name and email come from registration and stay. */
export default function EditProfileModal({ profile, onClose, onSaved }) {
  const [form, setForm] = useState({
    phone: profile.phone,
    address_line: profile.address_line,
    city: profile.city,
    state: profile.state,
    pincode: profile.pincode,
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const field = (name) => ({
    value: form[name],
    onChange: (e) => setForm({ ...form, [name]: e.target.value }),
  });

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSaved(await api("/me/profile", { method: "PATCH", body: form }));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Modal title="Edit personal details" icon={Pencil} onClose={onClose} busy={busy}
      subtitle="Your name and email come from your registration and cannot be changed here.">
      <form className="modal-form" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <label className="field">
          <span className="field-label">Mobile number</span>
          <span className="field-box">
            <input required inputMode="numeric" pattern="(\+91)?[\s-]?[6-9][0-9\s-]{9,12}"
              placeholder="10-digit mobile number" {...field("phone")} />
          </span>
        </label>
        <label className="field">
          <span className="field-label">Address</span>
          <span className="field-box">
            <input required minLength={3} maxLength={160} {...field("address_line")} />
          </span>
        </label>
        <div className="form-row">
          <label className="field">
            <span className="field-label">City</span>
            <span className="field-box"><input required minLength={2} maxLength={60} {...field("city")} /></span>
          </label>
          <label className="field">
            <span className="field-label">State</span>
            <span className="field-box"><input required minLength={2} maxLength={60} {...field("state")} /></span>
          </label>
          <label className="field">
            <span className="field-label">PIN code</span>
            <span className="field-box"><input required pattern="[1-9][0-9]{5}" maxLength={6} {...field("pincode")} /></span>
          </label>
        </div>
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy}>
            {busy ? <Spinner label="Saving" /> : "Save changes"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}