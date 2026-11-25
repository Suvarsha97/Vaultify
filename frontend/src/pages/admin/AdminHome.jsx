import {
  BarChart3,
  ListChecks,
  ScrollText,
  ShieldCheck,
  Shuffle,
  Siren,
  Users,
  UsersRound,
  Wallet,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext.jsx";

const TILES = [
  { to: "/agent/admin/staff", icon: Users, title: "Staff", text: "Add people, set roles and specialist teams, deactivate or unlock accounts." },
  { to: "/agent/admin/assignments", icon: Shuffle, title: "Ticket Assignment", text: "Who works on which ticket, workloads, and reassigning tickets in bulk." },
  { to: "/agent/admin/incidents", icon: Siren, title: "Incidents", text: "Many customers with the same problem: review, confirm, dismiss or resolve, and approve the update." },
  { to: "/agent/admin/customers", icon: UsersRound, title: "Customers", text: "Customer profiles, simulated accounts and cards; block or unblock cards." },
  { to: "/agent/admin/payment-cases", icon: Wallet, title: "Payment Cases", text: "Card and payment tickets, and recording how each case ended." },
  { to: "/agent/admin/analytics", icon: BarChart3, title: "Analytics", text: "Workload, outcomes, reopen and escalation rates, AI quality." },
  { to: "/agent/admin/audit", icon: ScrollText, title: "Audit Log", text: "Every AI and human action on every ticket." },
  { to: "/agent/admin/security", icon: ShieldCheck, title: "Security Events", text: "Sign-ins, lockouts, resets, malware detections and staff changes." },
  { to: "/agent", icon: ListChecks, title: "Agent Console", text: "Work on tickets like an agent: queue, review, approve and assign." },
];

/** The Admin Portal's home: where admins land after signing in. */
export default function AdminHome() {
  const { user } = useAuth();
  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>Admin Portal</h1>
          <p className="muted">Welcome, {user?.display_name}. What would you like to manage?</p>
        </div>
      </div>
      <div className="admin-tiles">
        {TILES.map(({ to, icon: Icon, title, text }) => (
          <Link key={to} to={to} className="card admin-tile">
            <Icon size={26} aria-hidden="true" />
            <strong>{title}</strong>
            <span className="muted small">{text}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}