import {
  ArrowRight,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  ClipboardList,
  Eye,
  EyeOff,
  Inbox,
  MessageCircle,
  Ticket,
  Wallet,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import CardStack from "../../components/CardStack.jsx";
import ServiceGrid from "../../components/ServiceGrid.jsx";
import VaultArt from "../../components/VaultArt.jsx";
import { Spinner, StatusPill, formatDateTime } from "../../components/ui.jsx";
import { openPenny } from "../../helpCategories.js";
import { inr } from "../../money.js";

const FINISHED = ["Resolved", "Closed", "Rejected"];
const CARD_STATUS = { active: "Active", blocked: "Blocked", expired: "Expired", frozen: "Frozen", closed: "Closed" };
const shortDate = (value) =>
  new Date(value).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

/** "Your tickets": counts, the latest three, or a friendly empty state. */
function TicketsPanel({ tickets }) {
  const waiting = (tickets || []).filter((t) => t.action_required);
  const open = (tickets || []).filter((t) => !FINISHED.includes(t.status_label));
  const done = (tickets || []).filter((t) => FINISHED.includes(t.status_label));
  const latest = (tickets || []).slice(0, 3);

  return (
    <div className="card home-panel" aria-labelledby="home-tickets-title">
      <div className="home-panel-head">
        <h2 id="home-tickets-title">
          <ClipboardList size={20} aria-hidden="true" /> Your tickets
        </h2>
        <Link to="/my-tickets">View all</Link>
      </div>
      <div className="ticket-stats">
        <div><strong>{open.length}</strong><span>Open</span></div>
        <div className={waiting.length ? "stat-alert" : undefined}>
          <strong>{waiting.length}</strong><span>Need your reply</span>
        </div>
        <div><strong>{done.length}</strong><span>Completed</span></div>
      </div>
      {!tickets && <Spinner label="Loading your tickets" />}
      {tickets && latest.length === 0 && (
        <div className="home-empty">
          <span className="home-empty-icon"><Inbox size={26} aria-hidden="true" /></span>
          <strong>No tickets yet</strong>
          <p className="muted">Penny or the Help Centre can often answer straight away.</p>
          <div className="home-empty-actions">
            <button type="button" className="btn btn-outline btn-small" onClick={openPenny}>
              <MessageCircle size={16} aria-hidden="true" /> Ask Penny
            </button>
            <Link to="/tickets/new" className="btn btn-primary btn-small">
              <Ticket size={16} aria-hidden="true" /> Raise a Ticket
            </Link>
          </div>
        </div>
      )}
      <ul className="mini-tickets">
        {latest.map((ticket) => (
          <li key={ticket.ticket_id}>
            <Link to={`/my-tickets/${ticket.ticket_id}`}>
              <span className="mini-ticket-subject">{ticket.subject}</span>
              <span className="muted small">
                {ticket.ticket_id} &middot; {formatDateTime(ticket.updated_at)}
              </span>
            </Link>
            <StatusPill label={ticket.status_label} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** "Your cards": a fanned stack of the customer's cards, their balance (hidden until they
 * choose to see it) and the next payment. */
function CardsPanel({ profile, failed }) {
  const [index, setIndex] = useState(0);
  const [showBalance, setShowBalance] = useState(false);
  const cards = profile?.cards || [];
  const current = cards.length ? index % cards.length : 0;
  const card = cards[current];
  const available = (profile?.accounts || []).reduce(
    (sum, account) => sum + Number(account.available_balance), 0);
  const next = profile?.payments?.[0];
  const move = (step) => setIndex((i) => (i + step + cards.length) % cards.length);

  return (
    <div className="card home-panel" aria-labelledby="home-cards-title">
      <div className="cards-head">
        <h2 id="home-cards-title">
          Your cards {cards.length > 0 && <span className="cards-count">{cards.length}</span>}
        </h2>
        <div className="cards-arrows">
          <button type="button" className="cards-arrow" onClick={() => move(-1)}
            disabled={cards.length < 2} aria-label="Previous card">
            <ChevronLeft size={16} />
          </button>
          <button type="button" className="cards-arrow" onClick={() => move(1)}
            disabled={cards.length < 2} aria-label="Next card">
            <ChevronRight size={16} />
          </button>
        </div>
      </div>

      {failed && <p className="muted">Your cards could not be loaded right now.</p>}
      {!profile && !failed && <Spinner label="Loading your cards" />}
      {profile && cards.length === 0 && <p className="muted">You have no cards with Vaultify yet.</p>}

      {card && (
        <>
          <CardStack cards={cards} index={current} />
          <div className="cards-meta">
            <div>
              <strong>{card.name}</strong>
              {card.kind === "credit" && (
                <span className="muted small"> &middot; {inr(card.available_credit)} credit available</span>
              )}
            </div>
            <StatusPill label={CARD_STATUS[card.status] || card.status} />
          </div>
          {cards.length > 1 && (
            <div className="cards-dots" role="tablist" aria-label="Your cards">
              {cards.map((c, i) => (
                <button key={c.card_id} type="button" role="tab" aria-selected={i === current}
                  aria-label={c.name} className={i === current ? "active" : undefined}
                  onClick={() => setIndex(i)} />
              ))}
            </div>
          )}
        </>
      )}

      {profile && (
        <div className="home-money">
          <div>
            <div className="balance-row">
              <Wallet size={18} aria-hidden="true" />
              <button type="button" className="balance-toggle" aria-pressed={showBalance}
                onClick={() => setShowBalance((shown) => !shown)}>
                {showBalance ? <EyeOff size={14} aria-hidden="true" /> : <Eye size={14} aria-hidden="true" />}
                {showBalance ? "Hide" : "View"}
              </button>
            </div>
            <span className="muted small">Available balance</span>
            {showBalance ? (
              <strong className="balance-value">{inr(available)}</strong>
            ) : (
              <strong className="balance-masked" aria-label="Balance hidden">&#8377; &bull;&bull;&bull;&bull;&bull;&bull;</strong>
            )}
          </div>
          <div>
            <CalendarClock size={18} aria-hidden="true" />
            <span className="muted small">Next payment</span>
            {next ? (
              <strong title={next.payee}>
                {inr(next.amount)} <span className="muted small">on {shortDate(next.due_date)}</span>
              </strong>
            ) : (
              <strong>None in 30 days</strong>
            )}
            {next && <span className="home-money-payee">{next.payee}</span>}
          </div>
        </div>
      )}
      <div className="cards-foot">
        <span className="muted small">Simulated demo data, not a real bank account.</span>
        <Link to="/profile" className="small">View all in My Profile</Link>
      </div>
    </div>
  );
}

/** "Hello, Shruti!": what needs attention, quick actions, tickets and cards, and every
 * banking service. */
export default function CustomerHome() {
  const { user } = useAuth();
  const [tickets, setTickets] = useState(null);
  const [profile, setProfile] = useState(null);
  const [profileFailed, setProfileFailed] = useState(false);

  useEffect(() => {
    api("/tickets/mine").then(setTickets).catch(() => setTickets([]));
    api("/me/profile").then(setProfile).catch(() => setProfileFailed(true));
  }, []);

  const waiting = (tickets || []).filter((t) => t.action_required);

  return (
    <div className="customer-home">
      <section className="welcome welcome-banner">
        <div className="welcome-text">
          <span className="welcome-kicker">{greeting()}</span>
          <h1>Hello, {user.display_name.split(" ")[0]}! {"\u{1F44B}"}</h1>
          <p>How can we help you today?</p>
        </div>
        <VaultArt />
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

      <section className="home-split" aria-label="Your tickets and cards">
        <TicketsPanel tickets={tickets} />
        <CardsPanel profile={profile} failed={profileFailed} />
      </section>

      <section aria-labelledby="services-title">
        <div className="home-panel-head">
          <h2 id="services-title" className="section-title">Banking services we support</h2>
          <Link to="/help">Help Centre</Link>
        </div>
        <ServiceGrid compact />
      </section>
    </div>
  );
}