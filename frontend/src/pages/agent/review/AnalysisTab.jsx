import { BookOpen, Sparkles, TriangleAlert } from "lucide-react";
import { ConfidenceBadge, PriorityBadge } from "../../../components/ui.jsx";
import { humanize } from "../../../constants.js";

/** AI Summary, priority decision and policy sources (the left and right cards). */
export default function AnalysisTab({ ticket }) {
  const failed = ticket.latest_run?.status === "failed";
  return (
    <div className="review-grid">
      <section className="card">
        <h2 className="card-title"><Sparkles size={18} aria-hidden="true" /> AI Summary</h2>
        {failed && (
          <div className="warning-note">
            <TriangleAlert size={16} aria-hidden="true" />
            The AI call failed ({ticket.latest_run.error_type}). Please triage this ticket manually.
          </div>
        )}
        <p>{ticket.summary || "No AI summary is available for this ticket."}</p>
        <dl className="detail-list compact">
          <div><dt>Detected Category</dt><dd>{ticket.category || "—"}</dd></div>
          <div><dt>Intent</dt><dd>{humanize(ticket.intent)}</dd></div>
          <div><dt>Sentiment</dt><dd>{humanize(ticket.sentiment)}</dd></div>
          <div>
            <dt>AI Confidence</dt>
            <dd><ConfidenceBadge level={ticket.confidence_level} score={ticket.confidence_score} /></dd>
          </div>
          <div><dt>Recommended Action</dt><dd>{ticket.recommended_action || "—"}</dd></div>
        </dl>
        {ticket.confidence_reasons.length > 0 && (
          <div className="reasons">
            <strong>Why this confidence level:</strong>
            <ul>{ticket.confidence_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          </div>
        )}

        <h3 className="subheading">Priority decision</h3>
        <div className="priority-decision">
          <span>AI suggested <PriorityBadge priority={ticket.ai_suggested_priority || "—"} /></span>
          <span>→</span>
          <span>Final <PriorityBadge priority={ticket.priority} /></span>
          {ticket.priority_overridden && <span className="pill pill-warning">Rules overrode the AI</span>}
        </div>
        <p className="muted small">{ticket.priority_reason}</p>
      </section>

      <section className="card">
        <h2 className="card-title"><BookOpen size={18} aria-hidden="true" /> Policy Sources</h2>
        {ticket.sources.length === 0 ? (
          <p className="muted">
            No policy source was used, so the customer will receive a safe acknowledgement
            instead of a factual answer.
          </p>
        ) : (
          <ul className="source-list">
            {ticket.sources.map((s) => (
              <li key={s.kb_doc_id}>
                <div className="source-head">
                  <strong>{s.title}</strong>
                  <span className="muted small">{s.kb_doc_id} · match {s.score.toFixed(2)}</span>
                </div>
                <details>
                  <summary>Show the policy text the draft used</summary>
                  <p className="pre-wrap small">{s.excerpt}</p>
                </details>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}