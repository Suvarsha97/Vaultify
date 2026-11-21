import { Check, Lightbulb, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { EmptyState, ErrorBanner, PageLoader, StatusPill, formatDateTime } from "../../components/ui.jsx";

const FILTERS = [["pending", "Pending"], ["promoted", "Promoted"], ["discarded", "Discarded"], ["", "All"]];
const LABEL = { pending: "Awaiting Review", promoted: "Approved", discarded: "Closed" };

/** The human-validated knowledge loop: agents suggest, only an admin can promote. */
export default function KbSuggestions() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const [filter, setFilter] = useState("pending");
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    const query = filter ? `?status_filter=${filter}` : "";
    api(`/agent/kb-suggestions${query}`).then(setItems).catch(setError);
  }, [filter]);

  useEffect(load, [load]);

  async function review(id, decision) {
    setError(null);
    try {
      await api(`/agent/kb-suggestions/${id}/review`, { method: "POST", body: { decision } });
      load();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>KB Suggestions</h1>
          <p className="muted">
            Replies agents marked as reusable. {isAdmin
              ? "Promote verified information, then add it to the matching policy page."
              : "Only an administrator can promote a suggestion."}
          </p>
        </div>
      </div>

      <div className="chip-row">
        {FILTERS.map(([value, label]) => (
          <button key={label} className={`filter-chip${filter === value ? " active" : ""}`}
            onClick={() => setFilter(value)}>
            {label}
          </button>
        ))}
      </div>

      <ErrorBanner error={error} />
      {!items ? (
        <PageLoader />
      ) : items.length === 0 ? (
        <div className="card"><EmptyState icon={Lightbulb} title="No suggestions here" /></div>
      ) : (
        <ul className="kb-list">
          {items.map((s) => (
            <li key={s.suggestion_id} className="card kb-card">
              <div className="kb-head">
                <StatusPill label={LABEL[s.status]} />
                <span className="muted small">
                  From <Link to={`/agent/tickets/${s.ticket_id}`}>{s.ticket_id}</Link> by{" "}
                  {s.created_by} · {formatDateTime(s.created_at)}
                </span>
              </div>
              <p className="pre-wrap">{s.proposed_text}</p>
              {s.reviewed_by && (
                <p className="muted small">Reviewed by {s.reviewed_by} · {formatDateTime(s.reviewed_at)}</p>
              )}
              {isAdmin && s.status === "pending" && (
                <div className="button-row">
                  <button className="btn btn-success" onClick={() => review(s.suggestion_id, "promote")}>
                    <Check size={18} /> Promote
                  </button>
                  <button className="btn btn-danger-outline" onClick={() => review(s.suggestion_id, "discard")}>
                    <X size={18} /> Discard
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}