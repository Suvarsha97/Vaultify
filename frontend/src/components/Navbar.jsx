import { Link, NavLink } from "react-router-dom";
import Logo from "./Logo.jsx";

const links = [
  { to: "/", label: "Home", end: true },
  { to: "/my-tickets", label: "My Tickets" },
  { to: "/support", label: "Support" },
];

export default function Navbar() {
  return (
    <header className="navbar">
      <nav className="navbar-inner" aria-label="Main">
        <Link to="/" className="brand">
          <Logo />
          Vaultify
        </Link>

        <div className="nav-links">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
            >
              {link.label}
            </NavLink>
          ))}
        </div>

        <div className="nav-actions">
          <Link to="/tickets/new" className="btn btn-primary">
            <span aria-hidden="true">+</span> Create Ticket
          </Link>
        </div>
      </nav>
    </header>
  );
}