import { ChevronDown, LogOut, MonitorSmartphone, UserRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { Avatar } from "./ui.jsx";

/** The avatar in the top-right corner: My Profile (customers) and the sign-out options. */
export default function UserMenu({ dark = false }) {
  const { user, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const menuRef = useRef(null);

  useEffect(() => {
    const close = (event) => {
      if (menuRef.current && !menuRef.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  // After signing out, the page's sign-in guard sends customers to /signin
  // and staff to /staff/signin.
  function handleSignOut() {
    setOpen(false);
    signOut();
  }

  // Ends every session on every device (e.g. after using a shared computer).
  async function handleSignOutEverywhere() {
    setOpen(false);
    try {
      await api("/auth/logout-all", { method: "POST" });
    } finally {
      signOut();
    }
  }

  if (!user) return null;
  return (
    <div className={`user-menu${dark ? " user-menu-dark" : ""}`} ref={menuRef}>
      <button className="user-menu-button" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
        <Avatar name={user.display_name} size={34} />
        <span className="user-menu-name">{user.display_name.split(" ")[0]}</span>
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      {open && (
        <div className="user-menu-panel" role="menu">
          <div className="user-menu-who">
            <strong>{user.display_name}</strong>
            <span>{user.email}</span>
            <span className="user-menu-role">{user.role}</span>
          </div>
          {user.kind === "customer" && (
            <button className="user-menu-item" role="menuitem"
              onClick={() => { setOpen(false); navigate("/profile"); }}>
              <UserRound size={16} aria-hidden="true" /> My Profile
            </button>
          )}
          <button className="user-menu-item" role="menuitem" onClick={handleSignOut}>
            <LogOut size={16} aria-hidden="true" /> Sign out
          </button>
          <button className="user-menu-item" role="menuitem" onClick={handleSignOutEverywhere}>
            <MonitorSmartphone size={16} aria-hidden="true" /> Sign out of all devices
          </button>
        </div>
      )}
    </div>
  );
}