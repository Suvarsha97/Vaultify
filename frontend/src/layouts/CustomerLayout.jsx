import { Bell, BookOpen, House, MessageCircle, Plus, Ticket } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../api/client.js";
import Logo from "../components/Logo.jsx";
import MobileMenu from "../components/MobileMenu.jsx";
import PennyLauncher from "../components/PennyLauncher.jsx";
import SiteFooter from "../components/SiteFooter.jsx";
import UserMenu from "../components/UserMenu.jsx";
import { openPenny } from "../helpCategories.js";

const links = [
  { to: "/home", label: "Home", icon: House },
  { to: "/help", label: "Help Centre", icon: BookOpen },
  { to: "/my-tickets", label: "My Tickets", icon: Ticket },
];

/** The signed-in customer area: main menu, Penny, ticket alerts and the footer. */
export default function CustomerLayout() {
  const location = useLocation();
  const [waiting, setWaiting] = useState(0);

  useEffect(() => {
    // The bell shows how many tickets are waiting for the customer to reply.
    api("/tickets/mine")
      .then((tickets) => setWaiting(tickets.filter((t) => t.action_required).length))
      .catch(() => {});
  }, [location.pathname]);

  const bellLabel = waiting
    ? `${waiting} ticket${waiting > 1 ? "s" : ""} need${waiting > 1 ? "" : "s"} your reply`
    : "No tickets need your reply";

  return (
    <div className="app-shell">
      <header className="navbar">
        <nav className="navbar-inner" aria-label="Main">
          <Link to="/home" className="brand">
            <Logo />
            Vaultify
          </Link>
          <div className="nav-links">
            {links.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <Icon size={16} aria-hidden="true" />
                {label}
              </NavLink>
            ))}
            <button type="button" className="nav-link" onClick={openPenny}>
              <MessageCircle size={16} aria-hidden="true" /> Ask Penny
            </button>
          </div>
          <div className="nav-actions">
            <Link to="/tickets/new" className="btn btn-primary nav-create">
              <Plus size={18} aria-hidden="true" /> Raise a Ticket
            </Link>
            <Link to="/my-tickets" className="icon-button bell" aria-label={bellLabel}
              title={bellLabel}>
              <Bell size={20} />
              {waiting > 0 && <span className="bell-count">{waiting}</span>}
            </Link>
            <UserMenu />
            <MobileMenu links={links}>
              <Link to="/tickets/new" className="btn btn-primary btn-block">
                <Plus size={18} aria-hidden="true" /> Raise a Ticket
              </Link>
              <button type="button" className="btn btn-outline btn-block" onClick={openPenny}>
                <MessageCircle size={18} aria-hidden="true" /> Ask Penny
              </button>
            </MobileMenu>
          </div>
        </nav>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
      <SiteFooter />
      <PennyLauncher />
    </div>
  );
}