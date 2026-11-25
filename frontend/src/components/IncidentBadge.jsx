import { Siren } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext.jsx";

const LABEL = { suspected: "Suspected", confirmed: "Confirmed", resolved: "Resolved", dismissed: "Dismissed" };

/** "Part of incident INC-…": leads and admins can open the incident; agents only see it. */
export default function IncidentBadge({ incidentId, status }) {
  const { user } = useAuth();
  if (!incidentId) return null;
  const text = (
    <>
      <Siren size={12} aria-hidden="true" /> {incidentId} · {LABEL[status] || status}
    </>
  );
  const className = `incident-badge incident-badge-${status}`;
  return ["admin", "lead"].includes(user?.role) ? (
    <Link to={`/agent/admin/incidents/${incidentId}`} className={className}
      title="Part of an incident: open it" onClick={(e) => e.stopPropagation()}>
      {text}
    </Link>
  ) : (
    <span className={className} title="This ticket is part of an incident">{text}</span>
  );
}