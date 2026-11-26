import { Menu, X } from "lucide-react";
import { useState } from "react";
import { NavLink, useLocation } from "react-router-dom";

/** The menu button shown on phones, where the top links do not fit. */
export default function MobileMenu({ links, children }) {
  const location = useLocation();
  const [openOn, setOpenOn] = useState(null); // the page the menu was opened on
  const open = openOn === location.pathname; // so it closes by itself after navigating

  return (
    <div className="mobile-menu">
      <button type="button" className="icon-button mobile-menu-button"
        aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open}
        onClick={() => setOpenOn(open ? null : location.pathname)}>
        {open ? <X size={22} /> : <Menu size={22} />}
      </button>
      {open && (
        <div className="mobile-menu-panel" role="menu">
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} role="menuitem"
              className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
              {Icon && <Icon size={18} aria-hidden="true" />} {label}
            </NavLink>
          ))}
          {children && <div className="mobile-menu-actions">{children}</div>}
        </div>
      )}
    </div>
  );
}