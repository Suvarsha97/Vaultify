import { Clock, Mail, MessageCircle, Phone, ShieldAlert, Ticket } from "lucide-react";
import { Link } from "react-router-dom";

// Contact details are the fictional demo values from the policy pages
// (KB-POL-CONTACT-01, KB-POL-SEC-01, KB-POL-GEN-01).
const contacts = [
  { icon: Phone, title: "Customer care", value: "1800-000-1000", note: "24x7, free within India" },
  { icon: ShieldAlert, title: "Fraud helpline", value: "1800-000-1234", note: "24x7: block your card first" },
  { icon: Mail, title: "Grievance officer", value: "grievance@vaultify.example", note: "If a complaint is not resolved in 30 days" },
];

const responseTimes = [
  ["P1: money lost or at risk", "within 4 hours, 24x7"],
  ["P2", "within 1 working day"],
  ["P3 and P4", "within 2 working days"],
];

export default function Support() {
  const openPenny = () => window.dispatchEvent(new Event("vaultify:open-penny"));
  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>Support</h1>
          <p className="muted">Different ways to reach Vaultify, and how fast we respond.</p>
        </div>
      </div>

      <div className="support-actions">
        <Link to="/tickets/new" className="home-card">
          <Ticket size={28} aria-hidden="true" />
          <h2>Raise a Ticket</h2>
          <p>Best for problems that need our team to look into your account.</p>
        </Link>
        <button type="button" className="home-card" onClick={openPenny}>
          <MessageCircle size={28} aria-hidden="true" />
          <h2>Chat with Penny</h2>
          <p>Quick answers to everyday banking questions.</p>
        </button>
      </div>

      <h2 className="section-title">Contact us</h2>
      <div className="contact-grid">
        {contacts.map(({ icon: Icon, title, value, note }) => (
          <div key={title} className="card contact-card">
            <Icon size={22} aria-hidden="true" />
            <strong>{title}</strong>
            <span className="contact-value">{value}</span>
            <span className="muted small">{note}</span>
          </div>
        ))}
      </div>

      <h2 className="section-title"><Clock size={18} aria-hidden="true" /> How fast we respond</h2>
      <div className="card">
        <dl className="detail-list">
          {responseTimes.map(([label, time]) => (
            <div key={label}><dt>{label}</dt><dd>{time}</dd></div>
          ))}
        </dl>
        <p className="muted small privacy-note">
          Vaultify will never ask for your OTP, PIN, CVV or password, by phone, chat or email.
        </p>
      </div>
    </div>
  );
}