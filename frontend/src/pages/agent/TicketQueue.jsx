import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../api/client.js";
import { ErrorBanner, Spinner } from "../../components/ui.jsx";
import { PRIORITIES } from "../../constants.js";
import QueueTable from "./QueueTable.jsx";

const PAGE_SIZE = 10;
const SCOPES = [
  ["all", "All tickets"],
  ["mine", "Assigned to me"],
  ["unassigned", "Unassigned"],
  ["my_queues", "My specialist queues"],
];

/** Ticket Queue: P1 first, filter chips with counts, search and pages. Filters live in the URL. */
export default function TicketQueue() {
  const [params, setParams] = useSearchParams();
  const priority = params.get("priority") || "";
  const search = params.get("search") || "";
  const view = params.get("view") || "open";
  const scope = params.get("scope") || "all";
  const page = Number(params.get("page") || 1);

  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [searchText, setSearchText] = useState(search);

  useEffect(() => {
    const query = new URLSearchParams({ view, scope, page, page_size: PAGE_SIZE });
    if (priority) query.set("priority", priority);
    if (search) query.set("search", search);
    api(`/agent/tickets?${query}`)
      .then((result) => {
        setData(result);
        setError(null);
      })
      .catch(setError);
  }, [priority, search, view, scope, page]);

  function update(changes) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) =>
      value ? next.set(key, value) : next.delete(key),
    );
    if (!("page" in changes)) next.delete("page"); // a new filter starts at page 1
    setParams(next);
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1>Ticket Queue</h1>
          <p className="muted">Review AI analysis, validate responses and take action.</p>
        </div>
      </div>

      <div className="card">
        <div className="chip-row scope-row" role="group" aria-label="Whose tickets">
          {SCOPES.map(([key, label]) => (
            <button key={key} className={`filter-chip${scope === key ? " active" : ""}`}
              onClick={() => update({ scope: key === "all" ? "" : key })}>
              {label}
            </button>
          ))}
        </div>
        <div className="queue-toolbar">
          <div className="chip-row" role="group" aria-label="Priority filter">
            <button className={`filter-chip${!priority ? " active" : ""}`}
              onClick={() => update({ priority: "" })}>
              All ({data?.counts.all ?? "…"})
            </button>
            {PRIORITIES.map((p) => (
              <button key={p} className={`filter-chip${priority === p ? " active" : ""}`}
                onClick={() => update({ priority: p })}>
                {p} ({data?.counts[p] ?? "…"})
              </button>
            ))}
          </div>
          <form className="queue-search" role="search"
            onSubmit={(e) => {
              e.preventDefault();
              update({ search: searchText.trim() });
            }}>
            <Search size={16} aria-hidden="true" />
            <input value={searchText} onChange={(e) => setSearchText(e.target.value)}
              placeholder="Ticket ID, customer or subject" aria-label="Search the queue" />
          </form>
          <label className="checkbox">
            <input type="checkbox" checked={view === "all"}
              onChange={(e) => update({ view: e.target.checked ? "all" : "" })} />
            Include resolved
          </label>
        </div>

        <ErrorBanner error={error} />
        {!data ? <Spinner /> : <QueueTable items={data.items} />}

        {data && pages > 1 && (
          <div className="pager">
            <button className="icon-button" disabled={page <= 1}
              onClick={() => update({ page: String(page - 1) })} aria-label="Previous page">
              <ChevronLeft size={18} />
            </button>
            <span>Page {page} of {pages}</span>
            <button className="icon-button" disabled={page >= pages}
              onClick={() => update({ page: String(page + 1) })} aria-label="Next page">
              <ChevronRight size={18} />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}