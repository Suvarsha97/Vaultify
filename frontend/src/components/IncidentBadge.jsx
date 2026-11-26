import { Siren } from "lucide-react";
import { Link } from "react-router-dom";

const LABEL = { suspected: "Suspected", confirmed: "Confirmed", resolved: "Resolved", dismissed: "Dismissed" };

/** "Part of incident INC-...": opens the incident group, where every ticket of the
 * incident is answered together with one reply. */
export default function IncidentBadge({ incidentId, status }) {
  if (!incidentId) return null;
  return (
    <Link to={`/agent/incident-groups/${incidentId}`}
      className={`incident-badge incident-badge-${status}`}
      title="Part of an incident: open its group" onClick={(e) => e.stopPropagation()}>
      <Siren size={12} aria-hidden="true" /> {incidentId} &middot; {LABEL[status] || status}
    </Link>
  );
}