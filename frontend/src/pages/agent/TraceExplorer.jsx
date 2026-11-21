import { Search, Waypoints } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, Spinner, formatDateTime } from "../../components/ui.jsx";
import { RunCard } from "./review/OtherTabs.jsx";

/** Find any AI run by trace ID (from an X-Trace-Id header or a log line), or browse by filter. */
export default function TraceExplorer() {
  const [params, setParams] = useSearchParams();
  const trace = params.get("trace") || "";
  const status = params.get("status") || "";
  const type = params.get("type") || "";
  const slow = params.get("slow") === "1";
  const selected = params.get("run") || "";

  const [traceText, setTraceText] = useState(trace);
  const [runs, setRuns] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const query = new URLSearchParams({ limit: 50 });
    if (trace) query.set("trace_id", trace);
    if (status) query.set("run_status", status);
    if (type) query.set("run_type", type);
    if (slow) query.set("slow_only", "true");
    api(`/observability/runs?${query}`)
      .then((result) => {
        setRuns(result);
        setError(null);
      })
      .catch(setError);
  }, [trace, status, type, slow]);

  useEffect(() => {
    if (!selected) return;
    api(`/observability/runs/${selected}`).then(setDetail).catch(setError);
  }, [selected]);

  function update(changes) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) =>
      value ? next.set(key, value) : next.delete(key),
    );
    setParams(next);
  }

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>Trace Explorer</h1>
          <p className="muted">
            Paste a trace ID from a response header or log line, or browse recent AI runs.
          </p>
        </div>
      </div>

      <div className="card">
        <form className="trace-search" role="search"
          onSubmit={(e) => {
            e.preventDefault();
            update({ trace: traceText.trim().toLowerCase(), run: "" });
          }}>
          <div className="queue-search">
            <Search size={16} aria-hidden="true" />
            <input value={traceText} onChange={(e) => setTraceText(e.target.value)}
              placeholder="Trace ID, e.g. a81fd05cf79945389e25239758571609"
              aria-label="Trace ID" maxLength={32} />
          </div>
          <button className="btn btn-primary">Find</button>
          {trace && (
            <button type="button" className="btn btn-outline"
              onClick={() => {
                setTraceText("");
                update({ trace: "", run: "" });
              }}>
              Clear
            </button>
          )}
        </form>

        <div className="queue-toolbar trace-filters">
          <select value={status} onChange={(e) => update({ status: e.target.value })}
            aria-label="Status">
            <option value="">Any status</option>
            <option value="success">Succeeded</option>
            <option value="failed">Failed</option>
          </select>
          <select value={type} onChange={(e) => update({ type: e.target.value })} aria-label="Run type">
            <option value="">Any run type</option>
            <option value="triage">Triage</option>
            <option value="chat">Chat</option>
            <option value="draft">Draft</option>
          </select>
          <label className="checkbox">
            <input type="checkbox" checked={slow}
              onChange={(e) => update({ slow: e.target.checked ? "1" : "" })} />
            Slow calls only
          </label>
        </div>

        <ErrorBanner error={error} />
        {!runs ? (
          <Spinner />
        ) : runs.length === 0 ? (
          <EmptyState icon={Waypoints} title="No runs found">
            Check the trace ID, or change the filters.
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="queue-table">
              <thead>
                <tr><th>When</th><th>Type</th><th>Status</th><th>Latency</th><th>Ticket</th><th>Trace ID</th></tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.run_id} tabIndex={0}
                    className={r.run_id === selected ? "selected-row" : undefined}
                    onClick={() => update({ run: r.run_id })}
                    onKeyDown={(e) => e.key === "Enter" && update({ run: r.run_id })}>
                    <td className="small">{formatDateTime(r.created_at)}</td>
                    <td>{r.run_type}</td>
                    <td>
                      <span className={`pill ${r.status === "success" ? "pill-success" : "pill-danger"}`}>
                        {r.status === "success" ? "success" : r.error_type}
                      </span>
                    </td>
                    <td>{r.latency_ms.toLocaleString()} ms</td>
                    <td>
                      {r.ticket_id ? (
                        <Link to={`/agent/tickets/${r.ticket_id}`} onClick={(e) => e.stopPropagation()}>
                          {r.ticket_id}
                        </Link>
                      ) : (
                        <span className="muted">Penny chat</span>
                      )}
                    </td>
                    <td className="mono small">{r.trace_id}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && detail && detail.run_id === selected && (
        <div className="trace-detail">
          <h2 className="section-title">Run detail</h2>
          <RunCard run={detail} />
        </div>
      )}
    </div>
  );
}