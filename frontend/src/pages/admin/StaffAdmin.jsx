import { Lock, Mail, Pencil, Power, UserPlus, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../api/client.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { ErrorBanner, PageLoader, formatDateTime } from "../../components/ui.jsx";
import { queueLabel } from "../../constants.js";
import StaffDialog from "./StaffDialog.jsx";

const ROLE_LABEL = { agent: "Agent", lead: "Lead", admin: "Admin" };

/** Admin: everyone who works in the Support Portal, and what they may do. */
export default function StaffAdmin() {
  const { user } = useAuth();
  const [staff, setStaff] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const [dialog, setDialog] = useState(null); // "new" or a staff member to edit
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/admin/staff").then(setStaff).catch(setError);
  }, []);

  function replace(saved) {
    setStaff((list) => {
      const found = list.some((p) => p.agent_code === saved.agent_code);
      return found
        ? list.map((p) => (p.agent_code === saved.agent_code ? saved : p))
        : [...list, saved];
    });
  }

  async function run(path, method, body, message) {
    setBusy(true);
    setError(null);
    try {
      replace(await api(path, { method, body }));
      setNotice(message);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  function toggleActive(person) {
    if (person.is_active) {
      const ok = window.confirm(
        `Deactivate ${person.display_name}? They are signed out at once, cannot sign in, ` +
          `and their ${person.open_tickets} open ticket(s) go back to Unassigned.`,
      );
      if (!ok) return;
    }
    run(`/admin/staff/${person.agent_code}`, "PATCH", { is_active: !person.is_active },
      person.is_active ? `${person.display_name} was deactivated.` : `${person.display_name} was reactivated.`);
  }

  if (!staff && error) return <ErrorBanner error={error} />;
  if (!staff) return <PageLoader />;
  const locked = (p) => p.locked_until && new Date(p.locked_until) > new Date();

  return (
    <div>
      <div className="page-heading">
        <div>
          <h1><Users size={26} aria-hidden="true" /> Staff</h1>
          <p className="muted">Add people, set their role and specialist teams, or deactivate them.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setDialog("new")}>
          <UserPlus size={18} /> Add staff
        </button>
      </div>

      {notice && <div className="notice" role="status">{notice}</div>}
      <ErrorBanner error={error} />

      <div className="card table-wrap">
        <table className="queue-table admin-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Code</th>
              <th>Role</th>
              <th>Specialist teams</th>
              <th>Open</th>
              <th>Pending</th>
              <th>Resolved</th>
              <th>Status</th>
              <th aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {staff.map((p) => (
              <tr key={p.agent_code} className={p.is_active ? "" : "row-inactive"}>
                <td>
                  <strong>{p.display_name}</strong>
                  {p.agent_code === user.user_id && <span className="muted small"> (you)</span>}
                  <div className="muted small">{p.email}{p.phone ? ` · +91 ${p.phone}` : ""}</div>
                </td>
                <td className="mono small">{p.agent_code}</td>
                <td>{ROLE_LABEL[p.role]}</td>
                <td className="small">
                  {p.queues.length ? p.queues.map(queueLabel).join(", ") : <span className="muted">None</span>}
                </td>
                <td>{p.open_tickets}</td>
                <td>{p.pending_tickets}</td>
                <td>{p.resolved_tickets}</td>
                <td>
                  {!p.is_active ? (
                    <span className="pill pill-neutral">Inactive</span>
                  ) : locked(p) ? (
                    <span className="pill pill-danger" title={`Until ${formatDateTime(p.locked_until)}`}>
                      Locked
                    </span>
                  ) : (
                    <span className="pill pill-success">Active</span>
                  )}
                </td>
                <td className="admin-actions">
                  <button className="icon-button" title="Edit" aria-label={`Edit ${p.display_name}`}
                    onClick={() => setDialog(p)} disabled={busy}>
                    <Pencil size={16} />
                  </button>
                  {locked(p) && (
                    <button className="icon-button" title="Unlock sign-in" disabled={busy}
                      aria-label={`Unlock ${p.display_name}`}
                      onClick={() => run(`/admin/staff/${p.agent_code}`, "PATCH", { unlock: true },
                        `${p.display_name} can sign in again.`)}>
                      <Lock size={16} />
                    </button>
                  )}
                  {p.is_active && (
                    <button className="icon-button" title="Resend the 'choose your password' email"
                      aria-label={`Resend invitation to ${p.display_name}`} disabled={busy}
                      onClick={() => run(`/admin/staff/${p.agent_code}/invite`, "POST", undefined,
                        `Invitation sent again to ${p.email}.`)}>
                      <Mail size={16} />
                    </button>
                  )}
                  {p.agent_code !== user.user_id && (
                    <button className="icon-button" disabled={busy}
                      title={p.is_active ? "Deactivate" : "Reactivate"}
                      aria-label={`${p.is_active ? "Deactivate" : "Reactivate"} ${p.display_name}`}
                      onClick={() => toggleActive(p)}>
                      <Power size={16} />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {dialog && (
        <StaffDialog
          person={dialog === "new" ? null : dialog}
          isMe={dialog !== "new" && dialog.agent_code === user.user_id}
          onClose={() => setDialog(null)}
          onSaved={(saved, editing) => {
            replace(saved);
            setDialog(null);
            setNotice(editing
              ? `${saved.display_name} was updated.`
              : `${saved.display_name} was added and has been emailed an invitation.`);
          }}
        />
      )}
    </div>
  );
}