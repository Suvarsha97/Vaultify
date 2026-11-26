import { ArrowLeft, CreditCard, History, Landmark, Lock, LockOpen, ShieldCheck, Ticket } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client.js";
import { ErrorBanner, PageLoader, PriorityBadge, StatusPill, formatDateTime } from "../../components/ui.jsx";
import { BLOCK_REASONS, productLabel } from "../../constants.js";
import { inr } from "../../money.js";
import { BlockCardDialog, UnblockCardDialog } from "./CardDialogs.jsx";

const STATUS = { active: "Active", blocked: "Blocked", expired: "Expired" };
const reasonLabel = (value) => BLOCK_REASONS.find(([key]) => key === value)?.[1] || value;

/** Admin: one customer, with their simulated accounts and cards, tickets and card history. */
export default function CustomerDetail() {
  const { customerId } = useParams();
  const [customer, setCustomer] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const [dialog, setDialog] = useState(null); // { kind: "block" | "unblock", card }

  const load = useCallback(
    () => api(`/admin/customers/${customerId}`).then(setCustomer).catch(setError),
    [customerId],
  );
  useEffect(() => { load(); }, [load]);

  if (error && !customer) return <ErrorBanner error={error} />;
  if (!customer) return <PageLoader />;

  function done(card, what) {
    setDialog(null);
    setNotice(`${card.name} was ${what}. The customer has been emailed.`);
    load();
  }

  return (
    <div>
      <Link to="/agent/admin/customers" className="back-link"><ArrowLeft size={16} /> Customers</Link>
      <div className="page-heading">
        <div>
          <h1>{customer.full_name}</h1>
          <p className="muted">
            Customer ID <strong>{customer.customer_number || "—"}</strong> · {customer.email}
            {customer.phone && <> · +91 {customer.phone}</>}
          </p>
        </div>
      </div>
      <div className="demo-notice" role="note">
        <ShieldCheck size={18} aria-hidden="true" /> Simulated demo data. Card and account numbers are always masked.
      </div>
      {notice && <div className="notice" role="status">{notice}</div>}

      <div className="analytics-grid">
        <section className="card">
          <h2 className="card-title"><Landmark size={18} aria-hidden="true" /> Profile and account</h2>
          <dl className="detail-list">
            <div><dt>Address</dt><dd>{customer.address || "—"}</dd></div>
            <div><dt>Occupation</dt><dd>{customer.occupation || "—"}</dd></div>
            {customer.accounts.map((a) => (
              <div key={a.masked_number}>
                <dt>{a.account_type === "savings" ? "Savings" : "Current"} account {a.masked_number}</dt>
                <dd>
                  Available {inr(a.available_balance)} · total {inr(a.balance)} · {a.ifsc}
                  {" "}· <StatusPill label={STATUS[a.status] || a.status} />
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="card">
          <h2 className="card-title"><CreditCard size={18} aria-hidden="true" /> Cards</h2>
          <table className="queue-table admin-table">
            <thead><tr><th>Card</th><th>Number</th><th>Expiry</th><th>Status</th><th aria-label="Actions" /></tr></thead>
            <tbody>
              {customer.cards.map((c) => (
                <tr key={c.card_id}>
                  <td>
                    <strong>{c.name}</strong>
                    {c.credit_limit && (
                      <div className="muted small">Limit {inr(c.credit_limit)} · available {inr(c.available_credit)}</div>
                    )}
                  </td>
                  <td className="mono small nowrap">{c.masked_number}</td>
                  <td className="small">{c.expiry}</td>
                  <td>
                    <StatusPill label={STATUS[c.status]} />
                    {c.blocked_reason && <div className="muted small">{reasonLabel(c.blocked_reason)}</div>}
                  </td>
                  <td className="admin-actions">
                    {c.status === "active" && (
                      <button className="btn btn-outline btn-small" onClick={() => setDialog({ kind: "block", card: c })}>
                        <Lock size={14} /> Block
                      </button>
                    )}
                    {c.status === "blocked" && (
                      <button className="btn btn-outline btn-small" onClick={() => setDialog({ kind: "unblock", card: c })}>
                        <LockOpen size={14} /> Unblock
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>

      <section className="card">
        <h2 className="card-title"><Ticket size={18} aria-hidden="true" /> Tickets ({customer.tickets.length})</h2>
        {customer.tickets.length === 0 ? <p className="muted">No tickets.</p> : (
          <table className="queue-table admin-table">
            <thead><tr><th>Ticket</th><th>Subject</th><th>Product</th><th>Priority</th><th>Status</th><th>Assigned to</th></tr></thead>
            <tbody>
              {customer.tickets.map((t) => (
                <tr key={t.ticket_id}>
                  <td><Link className="ticket-link" to={`/agent/tickets/${t.ticket_id}`}>{t.ticket_id}</Link></td>
                  <td>
                    {t.subject}
                    {t.card_or_payment && <span className="pill pill-warning pill-inline">card / payment</span>}
                  </td>
                  <td>{productLabel(t.product)}</td>
                  <td><PriorityBadge priority={t.priority} /></td>
                  <td><StatusPill label={t.status_label} /></td>
                  <td className={t.assigned_agent_name ? "" : "muted"}>{t.assigned_agent_name || "Unassigned"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <h2 className="card-title"><History size={18} aria-hidden="true" /> Card history</h2>
        {customer.card_actions.length === 0 ? <p className="muted">No card actions yet.</p> : (
          <table className="queue-table admin-table">
            <thead><tr><th>When</th><th>Card</th><th>Action</th><th>Reason / note</th><th>Ticket</th><th>By</th></tr></thead>
            <tbody>
              {customer.card_actions.map((a) => (
                <tr key={a.action_id}>
                  <td className="small nowrap">{formatDateTime(a.created_at)}</td>
                  <td>{a.card_name}</td>
                  <td>{a.action === "block" ? "Blocked" : "Unblocked"}{a.verified && <span className="muted small"> · password confirmed</span>}</td>
                  <td className="small">{a.reason ? reasonLabel(a.reason) : ""}{a.note ? ` · ${a.note}` : ""}</td>
                  <td className="small">{a.ticket_id || "—"}</td>
                  <td className="mono small">{a.admin_code}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {dialog?.kind === "block" && (
        <BlockCardDialog card={dialog.card} tickets={customer.tickets} onClose={() => setDialog(null)}
          onDone={(card) => done(card, "blocked")} />
      )}
      {dialog?.kind === "unblock" && (
        <UnblockCardDialog card={dialog.card} tickets={customer.tickets} onClose={() => setDialog(null)}
          onDone={(card) => done(card, "unblocked")} />
      )}
    </div>
  );
}