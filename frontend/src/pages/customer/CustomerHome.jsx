import {
  ArrowRight,
  CircleAlert,
  ClipboardList,
  CreditCard,
  HandCoins,
  Landmark,
  LayoutGrid,
  MessageCircle,
  Ticket,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import penny from "../../assets/penny.png";
import { api } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";

const quickHelp = [
  { label: "Card & Payments", product: "cards", icon: CreditCard },
  { label: "Accounts", product: "accounts", icon: Landmark },
  { label: "Loans", product: "loans", icon: HandCoins },
  { label: "Other Services", product: "other", icon: LayoutGrid },
];

/** "Hello, Shruti! How can we help you today?" */
export default function CustomerHome() {
  const { user } = useAuth();
  const [waiting, setWaiting] = useState([]);

  useEffect(() => {
    // Remind the customer about tickets where the agent is waiting for them.
    api("/tickets/mine")
      .then((tickets) => setWaiting(tickets.filter((t) => t.action_required)))
      .catch(() => {});
  }, []);

  const openPenny = () => window.dispatchEvent(new Event("vaultify:open-penny"));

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

      <section className="home-cards">
        <Link to="/tickets/new" className="home-card">
          <Ticket size={30} aria-hidden="true" />
          <h2>Raise a Ticket</h2>
          <p>Report an issue or request support from our team.</p>
          <span className="home-card-go"><ArrowRight size={18} /></span>
        </Link>
        <Link to="/my-tickets" className="home-card">
          <ClipboardList size={30} aria-hidden="true" />
          <h2>My Tickets</h2>
          <p>View and track your support requests.</p>
          <span className="home-card-go"><ArrowRight size={18} /></span>
        </Link>
        <button type="button" className="home-card" onClick={openPenny}>
          <MessageCircle size={30} aria-hidden="true" />
          <h2>Chat with Penny</h2>
          <p>Get instant answers to your banking questions.</p>
          <span className="home-card-go"><ArrowRight size={18} /></span>
        </button>
      </section>

      <section>
        <h2 className="section-title">Quick Help</h2>
        <div className="quick-help">
          {quickHelp.map(({ label, product, icon: Icon }) => (
            <Link key={product} to={`/tickets/new?product=${product}`} className="chip">
              <Icon size={18} aria-hidden="true" /> {label}
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}