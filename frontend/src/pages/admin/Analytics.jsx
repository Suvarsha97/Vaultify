import {
  BarChart3,
  CircleCheck,
  Clock,
  Hourglass,
  Inbox,
  RotateCcw,
  ArrowUpRight,
  Bot,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, PageLoader } from "../../components/ui.jsx";
import { humanize, productLabel } from "../../constants.js";

const percent = (value) => `${Math.round(value * 1000) / 10}%`;

function ChartCard({ title, rows }) {
  // Horizontal bars, so long labels ("Awaiting Customer", "Payments & Transfers") stay readable.
  return (
    <div className="card">
      <h2 className="card-title">{title}</h2>
      {rows.length === 0 ? (
        <EmptyState title="No data yet" />
      ) : (
        <ResponsiveContainer width="100%" height={Math.max(120, rows.length * 34 + 30)}>
          <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" horizontal={false} />
            <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12 }} />
            <YAxis type="category" dataKey="label" width={150} tick={{ fontSize: 12 }} />
            <Tooltip />
            <Bar dataKey="count" name="Tickets" fill="#7357f0" radius={[0, 6, 6, 0]} barSize={18} />
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}

/** Admin: workload, outcomes and quality, computed live from the database. */
export default function Analytics() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api("/admin/analytics").then(setData).catch(setError);
  }, []);

  if (error) return <ErrorBanner error={error} />;
  if (!data) return <PageLoader />;

  const cards = [
    { label: "Total Tickets", value: data.total_tickets, icon: Inbox },
    { label: "Open", value: data.open_tickets, icon: Hourglass, tone: "warning" },
    { label: "Resolved / Closed", value: data.resolved_tickets, icon: CircleCheck, tone: "success" },
    {
      label: "Avg. Resolution",
      value: data.avg_resolution_hours != null ? `${data.avg_resolution_hours} h` : "—",
      icon: Clock,
    },
    { label: "Reopen Rate", value: percent(data.reopen_rate), icon: RotateCcw },
    { label: "Escalation Rate", value: percent(data.escalation_rate), icon: ArrowUpRight },
  ];

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><BarChart3 size={26} aria-hidden="true" /> Analytics</h1>
          <p className="muted">Live figures from the Vaultify database.</p>
        </div>
      </div>

      <div className="stat-grid stat-grid-6">
        {cards.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className={`card stat-card${tone ? ` stat-${tone}` : ""}`}>
            <Icon size={22} aria-hidden="true" />
            <span className="stat-label">{label}</span>
            <strong className="stat-value">{value}</strong>
          </div>
        ))}
      </div>

      <div className="analytics-grid">
        <ChartCard title="Tickets by status" rows={data.by_status} />
        <ChartCard title="Tickets by priority" rows={data.by_priority} />
        <ChartCard title="Tickets by product"
          rows={data.by_product.map((r) => ({ ...r, label: productLabel(r.label) }))} />
        <ChartCard title="Escalations by specialist team" rows={data.escalations_by_queue} />
      </div>

      <div className="analytics-grid">
        <div className="card">
          <h2 className="card-title">Workload by person</h2>
          <table className="queue-table admin-table">
            <thead><tr><th>Name</th><th>Open tickets assigned</th><th>Resolved (30 days)</th></tr></thead>
            <tbody>
              {data.workload.map((w) => (
                <tr key={w.agent_code}>
                  <td>{w.display_name} <span className="muted small mono">{w.agent_code}</span></td>
                  <td>{w.open_assigned}</td>
                  <td>{w.resolved_30_days}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="card">
          <h2 className="card-title"><Bot size={18} aria-hidden="true" /> AI and security</h2>
          <dl className="analytics-facts">
            <div><dt>AI runs (30 days)</dt><dd>{data.ai_runs_30_days}</dd></div>
            <div><dt>AI failure rate (30 days)</dt><dd>{percent(data.ai_failure_rate)}</dd></div>
          </dl>
          <h3 className="small muted">Security events, last 7 days</h3>
          {data.security_events_7_days.length === 0 ? (
            <p className="muted small">None.</p>
          ) : (
            <ul className="analytics-list">
              {data.security_events_7_days.map((r) => (
                <li key={r.label}><span>{humanize(r.label)}</span><strong>{r.count}</strong></li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}