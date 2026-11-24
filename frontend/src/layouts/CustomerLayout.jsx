import { Bell, BookOpen, CircleHelp, House, Plus, Ticket } from "lucide-react";
import { Link, NavLink, Outlet } from "react-router-dom";
import Logo from "../components/Logo.jsx";
import PennyLauncher from "../components/PennyLauncher.jsx";
import UserMenu from "../components/UserMenu.jsx";

const links = [
  { to: "/home", label: "Home", icon: House },
  { to: "/help", label: "Help Centre", icon: BookOpen },
  { to: "/my-tickets", label: "My Tickets", icon: Ticket },
  { to: "/support", label: "Support", icon: CircleHelp },
];

/** The signed-in customer area: navbar with Create Ticket top-right, Penny bottom-right. */
export default function CustomerLayout() {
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
          </div>
          <div className="nav-actions">
            <Link to="/tickets/new" className="btn btn-primary">
              <Plus size={18} aria-hidden="true" /> Create Ticket
            </Link>
            <button className="icon-button" aria-label="Notifications">
              <Bell size={20} />
            </button>
            <UserMenu />
          </div>
        </nav>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
      <PennyLauncher />
    </div>
  );
}