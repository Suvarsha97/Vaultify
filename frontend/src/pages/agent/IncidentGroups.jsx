import { ArrowRight, Layers, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, Spinner, formatDateTime } from "../../components/ui.jsx";
import { productLabel } from "../../constants.js";
import { IncidentStatusPill } from "../admin/Incidents.jsx";

const VIEWS = [["open", "Open groups"], ["all", "All"]];

/** Incident Groups: tickets about the same problem, answered together with one reply. */
export default function IncidentGroups() {
  const [view, setView] = useState("open");
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api(`/agent/incident-groups?view=${view}`).then(setRows).catch(setError);
  }, [view]);

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><Layers size={26} aria-hidden="true" /> Incident Groups</h1>
          <p className="muted">
            Many customers reporting the same problem are grouped under one incident. Review
            the AI&apos;s reply once and send it to every ticket in the group.
          </p>
        </div>
      </div>
      <div className="chip-row scope-row">
        {VIEWS.map(([key, label]) => (
          <button key={key} className={`filter-chip${view === key ? " active" : ""}`}
            onClick={() => { setRows(null); setView(key); }}>
            {label}
          </button>
        ))}
      </div>
      <ErrorBanner error={error} />
      {!rows ? <Spinner /> : rows.length === 0 ? (
        <div className="card">
          <EmptyState icon={Layers} title="No incident groups">
            When several customers report the same problem, their tickets appear here together.
          </EmptyState>
        </div>
      ) : (
        <div className="group-list">
          {rows.map((g) => (
            <Link key={g.incident_id} to={`/agent/incident-groups/${g.incident_id}`}
              className={`card group-card group-card-${g.status}`}>
              <div className="group-card-head">
                <span className="small muted">{g.incident_id} &middot; {productLabel(g.category)}</span>
                <IncidentStatusPill status={g.status} />
              </div>
              <h2>{g.title}</h2>
              <p className="muted small group-card-text">{g.description}</p>
              <div className="group-card-stats">
                <span><Users size={15} aria-hidden="true" /> {g.customers} customers</span>
                <span>{g.tickets} tickets</span>
                {g.awaiting_reply > 0 && ["confirmed", "resolved"].includes(g.status) && (
                  <span className="group-awaiting">{g.awaiting_reply} waiting for the group reply</span>
                )}
                {g.status === "suspected" && <span className="flag-warning">Needs a supervisor to confirm</span>}
                {g.replied > 0 && <span className="group-done">{g.replied} answered</span>}
              </div>
              <div className="group-card-foot">
                <span className="small muted">Detected {formatDateTime(g.detected_at)}</span>
                <span className="group-open">Open group <ArrowRight size={16} aria-hidden="true" /></span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}