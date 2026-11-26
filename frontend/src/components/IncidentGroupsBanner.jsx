import { ArrowRight, Layers } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";

/** On the agent dashboard: incident groups whose tickets can be answered with one reply. */
export default function IncidentGroupsBanner() {
  const [groups, setGroups] = useState([]);

  useEffect(() => {
    api("/agent/incident-groups").then(setGroups).catch(() => setGroups([]));
  }, []);

  const ready = groups.filter((g) => ["confirmed", "resolved"].includes(g.status) && g.awaiting_reply > 0);
  const suspected = groups.filter((g) => g.status === "suspected");
  if (ready.length === 0 && suspected.length === 0) return null;
  const tickets = ready.reduce((sum, g) => sum + g.awaiting_reply, 0);

  return (
    <Link to="/agent/incident-groups" className="group-banner">
      <span className="group-banner-icon"><Layers size={22} aria-hidden="true" /></span>
      <span className="group-banner-text">
        <strong>
          {ready.length > 0
            ? `${ready.length} incident group${ready.length === 1 ? "" : "s"}: answer ${tickets} ticket${tickets === 1 ? "" : "s"} with one reply`
            : `${suspected.length} suspected incident${suspected.length === 1 ? "" : "s"} waiting for a supervisor`}
        </strong>
        <span className="small">
          Grouped tickets about the same problem. Review the reply once, send it to everyone.
        </span>
      </span>
      <ArrowRight size={18} aria-hidden="true" />
    </Link>
  );
}