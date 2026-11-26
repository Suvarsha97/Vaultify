import {
  Activity,
  BarChart3,
  Bell,
  Layers,
  Shuffle,
  Siren,
  UsersRound,
  Wallet,
  LayoutGrid,
  LayoutDashboard,
  Lightbulb,
  ListChecks,
  ScrollText,
  Search,
  ShieldCheck,
  Users,
  Waypoints,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import Logo from "../components/Logo.jsx";
import UserMenu from "../components/UserMenu.jsx";
import { Avatar } from "../components/ui.jsx";
import { useAuth } from "../auth/AuthContext.jsx";

const sections = [
  { to: "/agent", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/agent/queue", label: "Ticket Queue", icon: ListChecks },
  { to: "/agent/incident-groups", label: "Incident Groups", icon: Layers },
  { to: "/agent/observability", label: "Observability", icon: Activity },
  { to: "/agent/traces", label: "Trace Explorer", icon: Waypoints },
  { to: "/agent/kb", label: "KB Suggestions", icon: Lightbulb },
];

// Shown to admins only (the server also refuses these pages to everyone else).
const adminSections = [
  { to: "/agent/admin", label: "Overview", icon: LayoutGrid, end: true },
  { to: "/agent/admin/staff", label: "Staff", icon: Users },
  { to: "/agent/admin/assignments", label: "Ticket Assignment", icon: Shuffle },
  { to: "/agent/admin/incidents", label: "Incidents", icon: Siren },
  { to: "/agent/admin/customers", label: "Customers", icon: UsersRound },
  { to: "/agent/admin/payment-cases", label: "Payment Cases", icon: Wallet },
  { to: "/agent/admin/audit", label: "Audit Log", icon: ScrollText },
  { to: "/agent/admin/security", label: "Security Events", icon: ShieldCheck },
  { to: "/agent/admin/analytics", label: "Analytics", icon: BarChart3 },
];

/** The Support Agent Portal: dark sidebar on the left, search bar on top. */
export default function AgentLayout() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [search, setSearch] = useState("");

  function submitSearch(event) {
    event.preventDefault();
    navigate(`/agent/queue?search=${encodeURIComponent(search.trim())}`);
  }

  return (
    <div className="agent-shell">
      <aside className="agent-sidebar">
        <div className="agent-brand">
          <Logo size={34} />
          <div>
            <div className="agent-brand-name">Vaultify</div>
            <div className="agent-brand-sub">
              {user?.role === "admin" ? "Admin Portal" : "Agent Console"}
            </div>
          </div>
        </div>
        <nav className="agent-nav" aria-label="Staff">
          {user?.role === "admin" && <div className="agent-nav-heading">Agent Console</div>}
          {sections.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => `agent-nav-link${isActive ? " active" : ""}`}
            >
              <Icon size={18} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
          {user?.role === "lead" && (
            <NavLink to="/agent/admin/assignments"
              className={({ isActive }) => `agent-nav-link${isActive ? " active" : ""}`}>
              <Shuffle size={18} aria-hidden="true" /> Ticket Assignment
            </NavLink>
          )}
          {user?.role === "lead" && (
            <NavLink to="/agent/admin/incidents"
              className={({ isActive }) => `agent-nav-link${isActive ? " active" : ""}`}>
              <Siren size={18} aria-hidden="true" /> Incidents
            </NavLink>
          )}
          {user?.role === "admin" && (
            <>
              <div className="agent-nav-heading">Admin Portal</div>
              {adminSections.map(({ to, label, icon: Icon, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  className={({ isActive }) => `agent-nav-link${isActive ? " active" : ""}`}
                >
                  <Icon size={18} aria-hidden="true" />
                  {label}
                </NavLink>
              ))}
            </>
          )}
        </nav>
        <div className="agent-me">
          <Avatar name={user?.display_name} size={38} />
          <div>
            <div className="agent-me-name">{user?.display_name}</div>
            <div className="agent-me-role">Support {user?.role}</div>
          </div>
        </div>
      </aside>

      <div className="agent-main">
        <header className="agent-topbar">
          <form className="agent-search" onSubmit={submitSearch} role="search">
            <Search size={18} aria-hidden="true" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search by Ticket ID, customer, or subject…"
              aria-label="Search tickets"
            />
          </form>
          <button className="icon-button" aria-label="Notifications">
            <Bell size={20} />
          </button>
          <UserMenu />
        </header>
        <div className="agent-content">
          <Outlet />
        </div>
      </div>
    </div>
  );
}