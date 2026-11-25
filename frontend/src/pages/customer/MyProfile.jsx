import {
  Briefcase,
  CalendarClock,
  CalendarDays,
  CreditCard,
  Landmark,
  Mail,
  MapPin,
  Pencil,
  Phone,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../api/client.js";
import { Avatar, ErrorBanner, PageLoader, StatusPill } from "../../components/ui.jsx";
import EditProfileModal from "./EditProfileModal.jsx";

const money = (value) =>
  value == null
    ? "—"
    : `₹${Number(value).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const longDate = (value) =>
  new Date(value).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
const STATUS = { active: "Active", blocked: "Blocked", expired: "Expired", frozen: "Frozen", closed: "Closed" };
const ordinal = (day) => `${day}${["th", "st", "nd", "rd"][(day % 10 > 3 || [11, 12, 13].includes(day)) ? 0 : day % 10]}`;

function Detail({ icon: Icon, label, children }) {
  return (
    <div className="profile-detail">
      <Icon size={18} aria-hidden="true" />
      <div>
        <span className="muted small">{label}</span>
        <div>{children}</div>
      </div>
    </div>
  );
}

/** A card drawn like a real one, but with only the last 4 digits (nothing else exists). */
function CardVisual({ card }) {
  return (
    <div className={`bank-card bank-card-${card.tier}`}>
      <div className="bank-card-top">
        <span className="bank-card-bank">Vaultify</span>
        <span className="bank-card-kind">{card.kind === "credit" ? "Credit" : "Debit"}</span>
      </div>
      <div className="bank-card-number">{card.masked_number}</div>
      <div className="bank-card-bottom">
        <div>
          <span className="bank-card-label">Card holder</span>
          <span>{card.cardholder_name}</span>
        </div>
        <div>
          <span className="bank-card-label">Valid thru</span>
          <span>{card.expiry}</span>
        </div>
        <span className="bank-card-network">{card.network.toUpperCase()}</span>
      </div>
    </div>
  );
}

/** My Profile: personal details, accounts and cards (simulated demo data, saved once). */
export default function MyProfile() {
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState(null);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    api("/me/profile").then(setProfile).catch(setError);
  }, []);

  if (error && !profile) return <ErrorBanner error={error} />;
  if (!profile) return <PageLoader />;

  return (
    <div className="page profile-page">
      <div className="profile-header card">
        <Avatar name={profile.full_name} size={64} />
        <div>
          <h1>{profile.full_name}</h1>
          <p className="muted">Customer ID <strong>{profile.customer_number}</strong></p>
        </div>
      </div>

      <div className="demo-notice" role="note">
        <ShieldCheck size={18} aria-hidden="true" /> {profile.notice}
      </div>

      <section className="card profile-section">
        <div className="card-heading">
          <h2><UserRound size={20} aria-hidden="true" /> Personal details</h2>
          <button className="btn btn-outline btn-small" onClick={() => setEditing(true)}>
            <Pencil size={16} /> Edit
          </button>
        </div>
        <div className="profile-details">
          <Detail icon={Mail} label="Registered email">{profile.email}</Detail>
          <Detail icon={Phone} label="Registered mobile">+91 {profile.phone}</Detail>
          <Detail icon={CalendarDays} label="Date of birth">{longDate(profile.date_of_birth)}</Detail>
          <Detail icon={Briefcase} label="Occupation">{profile.occupation}</Detail>
          <Detail icon={MapPin} label="Address">
            {profile.address_line}, {profile.city}, {profile.state} {profile.pincode}
          </Detail>
        </div>
      </section>

      <section className="card profile-section">
        <h2><Landmark size={20} aria-hidden="true" /> Bank account</h2>
        {profile.accounts.map((a) => (
          <div key={a.account_id} className="account-panel">
            <div className="account-balance">
              <span className="muted small">Available balance</span>
              <strong>{money(a.available_balance)}</strong>
              <span className="muted small">Total balance {money(a.balance)}</span>
            </div>
            <dl className="account-facts">
              <div><dt>Account type</dt><dd>{a.account_type === "savings" ? "Savings Account" : "Current Account"}</dd></div>
              <div><dt>Account number</dt><dd className="mono">{a.masked_number}</dd></div>
              <div><dt>IFSC</dt><dd className="mono">{a.ifsc}</dd></div>
              <div><dt>Branch</dt><dd>{a.branch_name}</dd></div>
              <div><dt>Opened on</dt><dd>{longDate(a.opened_on)}</dd></div>
              <div><dt>Status</dt><dd><StatusPill label={STATUS[a.status]} /></dd></div>
            </dl>
          </div>
        ))}
      </section>

      <section className="profile-section">
        <h2 className="section-title"><CreditCard size={20} aria-hidden="true" /> My cards ({profile.cards.length})</h2>
        <div className="cards-grid">
          {profile.cards.map((c) => (
            <article key={c.card_id} className="card card-item">
              <CardVisual card={c} />
              <div className="card-item-head">
                <strong>{c.name}</strong>
                <StatusPill label={STATUS[c.status]} />
              </div>
              {c.kind === "credit" && (
                <dl className="account-facts card-limits">
                  <div><dt>Credit limit</dt><dd>{money(c.credit_limit)}</dd></div>
                  <div><dt>Available credit</dt><dd>{money(c.available_credit)}</dd></div>
                  <div><dt>Billing cycle</dt><dd>Statement on the {ordinal(c.billing_cycle_day)}</dd></div>
                  <div><dt>Payment due</dt><dd>On the {ordinal(c.payment_due_day)}</dd></div>
                </dl>
              )}
              <h3 className="small muted">Benefits</h3>
              <ul className="benefits">
                {c.benefits.map((b) => <li key={b}>{b}</li>)}
              </ul>
            </article>
          ))}
        </div>
      </section>

      <section className="card profile-section">
        <h2><CalendarClock size={20} aria-hidden="true" /> Upcoming payments (next 30 days)</h2>
        {profile.payments.length === 0 ? (
          <p className="muted">No scheduled payments in the next 30 days.</p>
        ) : (
          <table className="queue-table payments-table">
            <thead><tr><th>Due</th><th>Payment</th><th>Repeats</th><th className="amount">Amount</th></tr></thead>
            <tbody>
              {profile.payments.map((p) => (
                <tr key={p.payment_id}>
                  <td className="nowrap">{longDate(p.due_date)}</td>
                  <td>{p.payee}</td>
                  <td className="muted">{p.frequency === "monthly" ? "Monthly" : "Once"}</td>
                  <td className="amount">{money(p.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="muted small">
          Vaultify checks these against your <strong>available</strong> balance and alerts you
          if money may run short.
        </p>
      </section>

      {editing && (
        <EditProfileModal profile={profile} onClose={() => setEditing(false)}
          onSaved={(updated) => { setProfile(updated); setEditing(false); }} />
      )}
    </div>
  );
}