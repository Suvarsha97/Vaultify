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

/** The signed-in customer area: main menu, Penny and ticket alerts. */
export default function CustomerLayout() {
  const location = useLocation();
  const [waiting, setWaiting] = useState(0);
  const [unread, setUnread] = useState(0);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const again = () => setRefresh((n) => n + 1);
    window.addEventListener("vaultify:notifications-changed", again);
    return () => window.removeEventListener("vaultify:notifications-changed", again);
  }, []);

  useEffect(() => {
    // The bell: tickets waiting for the customer's reply, plus unread alerts.
    api("/tickets/mine")
      .then((tickets) => setWaiting(tickets.filter((t) => t.action_required).length))
      .catch(() => {});
    api("/me/notifications").then((data) => setUnread(data.unread)).catch(() => {});
  }, [location.pathname, refresh]);

  const total = waiting + unread;
  const bellLabel = total
    ? `${total} notification${total > 1 ? "s" : ""}: ${waiting} ticket repl${waiting === 1 ? "y" : "ies"}, ${unread} unread alert${unread === 1 ? "" : "s"}`
    : "No new notifications";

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
            <Link to="/notifications" className="icon-button bell" aria-label={bellLabel}
              title={bellLabel}>
              <Bell size={20} />
              {total > 0 && <span className="bell-count">{total}</span>}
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