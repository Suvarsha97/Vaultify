import { ShieldAlert } from "lucide-react";
import { useAuth } from "../../auth/AuthContext.jsx";
import { EmptyState } from "../../components/ui.jsx";

/** Admin pages are hidden from other staff. (The server refuses them too: this is only UX.) */
export default function AdminOnly({ children }) {
  const { user } = useAuth();
  if (user?.role !== "admin") {
    return (
      <div className="card">
        <EmptyState icon={ShieldAlert} title="Administrators only">
          This page is only available to Vaultify administrators.
        </EmptyState>
      </div>
    );
  }
  return children;
}