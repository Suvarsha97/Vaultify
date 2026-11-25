import { AlertTriangle, ChevronLeft, ChevronRight, Search, UsersRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, Spinner, formatDateTime } from "../../components/ui.jsx";

const PAGE_SIZE = 25;

/** Admin: registered customers with their (simulated) cards and complaints. */
export default function Customers() {
  const [search, setSearch] = useState("");
  const [applied, setApplied] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const query = new URLSearchParams({ page, page_size: PAGE_SIZE });
    if (applied) query.set("search", applied);
    setData(null);
    api(`/admin/customers?${query}`).then(setData).catch(setError);
  }, [applied, page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><UsersRound size={26} aria-hidden="true" /> Customers</h1>
          <p className="muted">Registered customers, their simulated cards and their card or payment complaints.</p>
        </div>
      </div>

      <form className="card admin-filters"
        onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(search.trim()); }}>
        <label>
          <span className="muted small">Search</span>
          <input value={search} placeholder="Name, email or customer ID (VLTC-…)"
            onChange={(e) => setSearch(e.target.value)} />
        </label>
        <button className="btn btn-primary"><Search size={16} /> Search</button>
      </form>

      <ErrorBanner error={error} />
      <div className="card table-wrap">
        {!data ? <Spinner /> : data.items.length === 0 ? (
          <EmptyState title="No customers found" />
        ) : (
          <table className="queue-table admin-table">
            <thead>
              <tr>
                <th>Customer</th><th>Customer ID</th><th>Cards</th><th>Open tickets</th>
                <th>Card / payment complaints</th><th>Registered</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.customer_id}>
                  <td>
                    <Link className="ticket-link" to={`/agent/admin/customers/${c.customer_id}`}>
                      {c.full_name}
                    </Link>
                    <div className="muted small">{c.email}</div>
                  </td>
                  <td className="mono small">{c.customer_number || "—"}</td>
                  <td>
                    {c.cards}
                    {c.blocked_cards > 0 && (
                      <span className="pill pill-danger pill-inline">{c.blocked_cards} blocked</span>
                    )}
                  </td>
                  <td>{c.open_tickets}</td>
                  <td>
                    {c.card_payment_tickets > 0 ? (
                      <span className="flag-warning">
                        <AlertTriangle size={14} aria-hidden="true" /> {c.card_payment_tickets}
                      </span>
                    ) : <span className="muted">0</span>}
                  </td>
                  <td className="small nowrap">{formatDateTime(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {data && pages > 1 && (
          <div className="pager">
            <button className="icon-button" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page">
              <ChevronLeft size={18} />
            </button>
            <span>Page {page} of {pages} · {data.total} customers</span>
            <button className="icon-button" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page">
              <ChevronRight size={18} />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}