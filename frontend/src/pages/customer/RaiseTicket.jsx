import {
  ArrowLeft,
  CircleCheck,
  Copy,
  CreditCard,
  Info,
  Mail,
  MessageSquare,
  NotebookPen,
  User,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { ErrorBanner, Spinner, TextField } from "../../components/ui.jsx";
import { PRODUCTS } from "../../constants.js";

const MAX_DESCRIPTION = 500;

/** The Raise Support Ticket form, then the "Your ticket has been submitted!" screen. */
export default function RaiseTicket() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const preselected = PRODUCTS.some((p) => p.value === params.get("product"))
    ? params.get("product")
    : "";
  const [form, setForm] = useState({ product: preselected, subject: "", description: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null);
  const [copied, setCopied] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setCreated(await api("/tickets", { method: "POST", body: form }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function copyId() {
    await navigator.clipboard.writeText(created.ticket_id);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  function raiseAnother() {
    setCreated(null);
    setForm({ product: "", subject: "", description: "" });
  }

  if (created) {
    return (
      <div className="card success-card">
        <CircleCheck size={72} className="success-icon" aria-hidden="true" />
        <h1>Your ticket has been submitted!</h1>
        <p className="muted">
          We&apos;ve received your request and our support team will review it shortly.
        </p>
        <div className="ticket-id-box">
          <span className="muted small">Ticket ID</span>
          <strong>{created.ticket_id}</strong>
          <button className="icon-button" onClick={copyId} aria-label="Copy ticket ID">
            <Copy size={18} />
          </button>
          {copied && <span className="copied">Copied!</span>}
        </div>
        <p className="info-line">
          <Info size={16} aria-hidden="true" /> You can track the status of your ticket anytime
          from My Tickets.
        </p>
        <div className="button-row">
          <Link to={`/my-tickets/${created.ticket_id}`} className="btn btn-primary">
            View My Ticket
          </Link>
          <button className="btn btn-outline" onClick={raiseAnother}>
            Raise Another Ticket
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="form-page">
      <button className="back-link" onClick={() => navigate(-1)}>
        <ArrowLeft size={18} /> Back
      </button>
      <h1>Raise Support Ticket</h1>
      <p className="muted">Tell us about your issue and we&apos;ll assist you soon.</p>

      <form className="card form-card" onSubmit={handleSubmit}>
        <ErrorBanner error={error} />
        <div className="field-grid">
          <TextField label="Name" icon={User} value={user.display_name} readOnly />
          <TextField label="Email" icon={Mail} value={user.email} readOnly />
        </div>

        <label className="field">
          <span className="field-label">Product *</span>
          <span className="field-box">
            <CreditCard size={18} className="field-icon" aria-hidden="true" />
            <select
              required
              value={form.product}
              onChange={(e) => setForm({ ...form, product: e.target.value })}
            >
              <option value="" disabled>Choose the product your issue is about</option>
              {PRODUCTS.map((p) => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
          </span>
        </label>

        <TextField
          label="Subject *"
          icon={MessageSquare}
          required
          minLength={3}
          maxLength={150}
          placeholder="e.g. Card not working"
          value={form.subject}
          onChange={(e) => setForm({ ...form, subject: e.target.value })}
        />

        <label className="field">
          <span className="field-label">Description *</span>
          <span className="field-box field-box-area">
            <NotebookPen size={18} className="field-icon" aria-hidden="true" />
            <textarea
              required
              minLength={10}
              maxLength={MAX_DESCRIPTION}
              rows={5}
              placeholder="What happened? Include dates and amounts. Never share your PIN, OTP or CVV."
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </span>
          <span className="field-counter">
            {form.description.length} / {MAX_DESCRIPTION}
          </span>
        </label>

        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? <Spinner label="Submitting your ticket" /> : "Submit Ticket"}
        </button>
      </form>
    </div>
  );
}