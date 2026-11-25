import { ShieldAlert } from "lucide-react";
import { useAuth } from "../../auth/AuthContext.jsx";
import { EmptyState } from "../../components/ui.jsx";

/** Admin pages are hidden from other staff. (The server refuses them too: this is only UX.)
 *  `roles` lets a page also open for leads, e.g. the Ticket Assignment board. */
export default function AdminOnly({ children, roles = ["admin"] }) {
  const { user } = useAuth();
  if (!roles.includes(user?.role)) {
    return (
      <div className="card">
        <EmptyState icon={ShieldAlert} title="Not available for your role">
          This page is only available to Vaultify {roles.includes("lead") ? "leads and " : ""}
          administrators.
        </EmptyState>
      </div>
    );
  }
  return children;
}