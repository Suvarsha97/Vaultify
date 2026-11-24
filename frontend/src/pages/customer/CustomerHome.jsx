import {
  ArrowRight,
  CircleAlert,
  ClipboardList,
  MessageCircle,
  ShieldCheck,
  Ticket,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import penny from "../../assets/penny.png";
import { api } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import ServiceGrid from "../../components/ServiceGrid.jsx";
import { StatusPill, formatDateTime } from "../../components/ui.jsx";
import { openPenny } from "../../helpCategories.js";

const FINISHED = ["Resolved", "Closed", "Rejected"];

/** "Hello, Shruti!": what needs attention, quick actions, tickets and every banking service. */
export default function CustomerHome() {
  const { user } = useAuth();
  const [tickets, setTickets] = useState(null);

  useEffect(() => {
    api("/tickets/mine").then(setTickets).catch(() => setTickets([]));
  }, []);

  const waiting = (tickets || []).filter((t) => t.action_required);
  const open = (tickets || []).filter((t) => !FINISHED.includes(t.status_label));
  const done = (tickets || []).filter((t) => FINISHED.includes(t.status_label));
  const latest = (tickets || []).slice(0, 3);

  return (
    <div className="customer-home">
      <section className="welcome">
        <div>
          <h1>Hello, {user.display_name.split(" ")[0]}! 👋</h1>
          <p>How can we help you today?</p>
        </div>
        <img src={penny} alt="" className="welcome-penny" />
      </section>

      {waiting.length > 0 && (
        <Link to={`/my-tickets/${waiting[0].ticket_id}`} className="action-banner">
          <CircleAlert size={20} aria-hidden="true" />
          <span>
            <strong>Action required:</strong> our team needs more information for{" "}
            {waiting[0].ticket_id} ({waiting[0].subject}).
          </span>
          <ArrowRight size={18} aria-hidden="true" />
        </Link>
      )}

      <section className="home-cards" aria-label="Quick actions">
        <button type="button" className="home-card" onClick={openPenny}>
          <MessageCircle size={30} aria-hidden="true" />
          <h2>Ask Penny</h2>
          <p>Instant answers about cards, payments, accounts, loans and more.</p>
          <span className="home-card-go"><ArrowRight size={18} /></span>
        </button>
        <Link to="/tickets/new" className="home-card">
          <Ticket size={30} aria-hidden="true" />
          <h2>Raise a Ticket</h2>
          <p>Need a person to look into your account? Our team will help.</p>
          <span className="home-card-go"><ArrowRight size={18} /></span>
        </Link>
        <Link to="/my-tickets" className="home-card">
          <ClipboardList size={30} aria-hidden="true" />
          <h2>My Tickets</h2>
          <p>Track your requests and read our replies.</p>
          <span className="home-card-go"><ArrowRight size={18} /></span>
        </Link>
      </section>

      <section className="home-overview">
        <div className="card home-tickets" aria-labelledby="home-tickets-title">
          <div className="home-panel-head">
            <h2 id="home-tickets-title">Your tickets</h2>
            <Link to="/my-tickets">View all</Link>
          </div>
          <div className="ticket-stats">
            <div><strong>{open.length}</strong><span>Open</span></div>
            <div className={waiting.length ? "stat-alert" : undefined}>
              <strong>{waiting.length}</strong><span>Need your reply</span>
            </div>
            <div><strong>{done.length}</strong><span>Completed</span></div>
          </div>
          {tickets && latest.length === 0 && (
            <p className="muted">No tickets yet. Penny or the Help Centre can often answer straight away.</p>
          )}
          <ul className="mini-tickets">
            {latest.map((ticket) => (
              <li key={ticket.ticket_id}>
                <Link to={`/my-tickets/${ticket.ticket_id}`}>
                  <span className="mini-ticket-subject">{ticket.subject}</span>
                  <span className="muted small">
                    {ticket.ticket_id} · {formatDateTime(ticket.updated_at)}
                  </span>
                </Link>
                <StatusPill label={ticket.status_label} />
              </li>
            ))}
          </ul>
        </div>

        <div className="card home-safety" aria-labelledby="home-safety-title">
          <span className="home-safety-icon"><ShieldCheck size={26} aria-hidden="true" /></span>
          <h2 id="home-safety-title">Stay safe</h2>
          <ul>
            <li>Vaultify never asks for your OTP, PIN, CVV or password.</li>
            <li>Lost your card? Block it in the app, or call 1800-000-1234 (24x7).</li>
            <li>Report fraud within 3 working days for full protection.</li>
          </ul>
          <Link to="/help/security">Security &amp; Fraud help <ArrowRight size={15} /></Link>
        </div>
      </section>

      <section aria-labelledby="services-title">
        <div className="home-panel-head">
          <h2 id="services-title" className="section-title">Explore banking services</h2>
          <Link to="/help">Help Centre</Link>
        </div>
        <ServiceGrid compact />
      </section>
    </div>
  );
}