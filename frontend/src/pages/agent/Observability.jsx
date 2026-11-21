import {
  Activity,
  CircleAlert,
  Gauge,
  ThumbsUp,
  Timer,
  TriangleAlert,
  Turtle,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../../api/client.js";
import { ErrorBanner, PageLoader } from "../../components/ui.jsx";

const WINDOWS = [
  { label: "Last 24 hours", hours: 24, bucket: "hour" },
  { label: "Last 7 days", hours: 168, bucket: "day" },
  { label: "Last 30 days", hours: 720, bucket: "day" },
];

const pct = (value) => (value == null ? "—" : `${(value * 100).toFixed(1)}%`);
const ms = (value) => (value == null ? "—" : `${Math.round(value).toLocaleString()} ms`);

function bucketLabel(iso, bucket) {
  const date = new Date(iso);
  return bucket === "hour"
    ? date.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

/** How the AI is doing: volume, failures, speed and usefulness. All from ai_runs and ai_feedback. */
export default function Observability() {
  const [windowIndex, setWindowIndex] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const current = WINDOWS[windowIndex];

  useEffect(() => {
    const { hours, bucket } = current;
    Promise.all([
      api(`/observability/summary?hours=${hours}`),
      api(`/observability/timeseries?hours=${hours}&bucket=${bucket}`),
      api(`/observability/feedback-trend?days=${Math.max(1, Math.round(hours / 24))}`),
      api("/observability/alerts"),
    ])
      .then(([summary, series, feedback, alerts]) => {
        setData({ summary, series, feedback, alerts: alerts.alerts });
        setError(null);
      })
      .catch(setError);
  }, [current]);

  if (error) return <ErrorBanner error={error} />;
  if (!data) return <PageLoader />;

  const { summary, alerts } = data;
  const fb = summary.feedback;
  const series = data.series.map((b) => ({
    label: bucketLabel(b.bucket_start, current.bucket),
    succeeded: b.runs - b.failed,
    failed: b.failed,
    p95: b.p95_ms,
  }));
  const feedback = data.feedback.map((d) => ({
    label: bucketLabel(d.day, "day"),
    helpful: Math.round(d.helpful_rate * 100),
    ratings: d.ratings,
  }));
  const editTarget = fb.no_or_minor_edit_rate;

  const cards = [
    { label: "AI runs", value: summary.runs.toLocaleString(), note: `${summary.succeeded} succeeded`, icon: Activity },
    { label: "Error rate", value: pct(summary.error_rate), note: `${summary.failed} failed`, icon: CircleAlert,
      tone: summary.error_rate >= 0.1 ? "danger" : "success" },
    { label: "p50 latency", value: ms(summary.p50_ms), note: "half of calls are faster", icon: Timer },
    { label: "p95 latency", value: ms(summary.p95_ms), note: "95% of calls are faster", icon: Gauge,
      tone: summary.p95_ms > summary.slow_call_threshold_ms ? "warning" : undefined },
    { label: "Slow calls", value: summary.slow_calls, note: `over ${summary.slow_call_threshold_ms.toLocaleString()} ms`,
      icon: Turtle, tone: summary.slow_calls > 0 ? "warning" : undefined },
    { label: "No or minor edits", value: pct(editTarget), note: `target ≥ 60% · ${fb.total} ratings`,
      icon: ThumbsUp, tone: editTarget == null ? undefined : editTarget >= 0.6 ? "success" : "danger" },
  ];

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>Observability</h1>
          <p className="muted">
            Computed live from the ai_runs and ai_feedback tables, so every number can be checked
            with SQL.
          </p>
        </div>
        <div className="chip-row" role="group" aria-label="Time window">
          {WINDOWS.map((w, index) => (
            <button key={w.hours} className={`filter-chip${index === windowIndex ? " active" : ""}`}
              onClick={() => setWindowIndex(index)}>
              {w.label}
            </button>
          ))}
        </div>
      </div>

      {alerts.length === 0 ? (
        <div className="notice">No alerts: the last 10 AI calls look healthy.</div>
      ) : (
        alerts.map((alert) => (
          <div key={alert.code} className={`alert-banner alert-${alert.severity}`}>
            <TriangleAlert size={18} aria-hidden="true" />
            <span>{alert.message}</span>
            <Link className="alert-link"
              to={`/agent/traces?${alert.code === "slow_calls" ? "slow=1" : "status=failed"}`}>
              Investigate →
            </Link>
          </div>
        ))
      )}

      <div className="stat-grid stat-grid-6">
        {cards.map(({ label, value, note, icon: Icon, tone }) => (
          <div key={label} className={`card stat-card${tone ? ` stat-${tone}` : ""}`}>
            <Icon size={22} aria-hidden="true" />
            <span className="stat-label">{label}</span>
            <strong className="stat-value">{value}</strong>
            <span className="muted small">{note}</span>
          </div>
        ))}
      </div>

      <div className="card chart-card">
        <h2 className="card-title">AI calls and p95 latency over time</h2>
        {series.length === 0 ? (
          <p className="muted">No AI calls in this window.</p>
        ) : (
          <ResponsiveContainer width="100%" height={300}>
            <ComposedChart data={series} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e4e0f5" />
              <XAxis dataKey="label" fontSize={12} />
              <YAxis yAxisId="runs" allowDecimals={false} fontSize={12}
                label={{ value: "calls", angle: -90, position: "insideLeft", fontSize: 12 }} />
              <YAxis yAxisId="ms" orientation="right" fontSize={12}
                tickFormatter={(v) => `${Math.round(v / 1000)}s`} />
              <Tooltip formatter={(value, name) => (name === "p95 latency" ? ms(value) : value)} />
              <Legend />
              <Bar yAxisId="runs" dataKey="succeeded" name="Succeeded" stackId="runs" fill="#7357f0" />
              <Bar yAxisId="runs" dataKey="failed" name="Failed" stackId="runs" fill="#d93a45" />
              <Line yAxisId="ms" dataKey="p95" name="p95 latency" stroke="#c26a00" strokeWidth={2}
                dot={{ r: 3 }} />
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>

      <div className="obs-grid">
        <div className="card">
          <h2 className="card-title">Error rate and p95 by model and run type</h2>
          <div className="table-wrap">
            <table className="queue-table static-table">
              <thead>
                <tr><th>Model</th><th>Run type</th><th>Runs</th><th>Failed</th><th>Error rate</th><th>p95</th></tr>
              </thead>
              <tbody>
                {summary.by_model_and_run_type.map((g) => (
                  <tr key={`${g.model_id}-${g.run_type}`}>
                    <td className="mono">{g.model_id}</td>
                    <td>{g.run_type}</td>
                    <td>{g.runs}</td>
                    <td>{g.failed}</td>
                    <td>{pct(g.error_rate)}</td>
                    <td>{ms(g.p95_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3 className="subheading">Errors by type</h3>
          {Object.keys(summary.errors_by_type).length === 0 ? (
            <p className="muted">No errors in this window.</p>
          ) : (
            <ul className="error-types">
              {Object.entries(summary.errors_by_type).map(([type, count]) => (
                <li key={type}>
                  <span className="pill pill-danger">{type}</span> {count}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card">
          <h2 className="card-title">Agent feedback on the AI</h2>
          <dl className="detail-list compact">
            <div><dt>Ratings</dt><dd>{fb.total}</dd></div>
            <div><dt>Marked helpful</dt><dd>{pct(fb.helpful_rate)}</dd></div>
            <div><dt>No edits</dt><dd>{fb.edit_levels.none}</dd></div>
            <div><dt>Minor edits</dt><dd>{fb.edit_levels.minor}</dd></div>
            <div><dt>Major edits</dt><dd>{fb.edit_levels.major}</dd></div>
          </dl>
          {feedback.length > 1 && (
            <ResponsiveContainer width="100%" height={180}>
              <LineChart data={feedback} margin={{ top: 16, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e0f5" />
                <XAxis dataKey="label" fontSize={12} />
                <YAxis domain={[0, 100]} unit="%" fontSize={12} />
                <Tooltip formatter={(value) => `${value}%`} />
                <Line dataKey="helpful" name="Helpful" stroke="#1f9d55" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  );
}