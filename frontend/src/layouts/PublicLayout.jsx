import { BookOpen, House } from "lucide-react";
import { Link, NavLink, Outlet } from "react-router-dom";
import Logo from "../components/Logo.jsx";
import MobileMenu from "../components/MobileMenu.jsx";
import PennyLauncher from "../components/PennyLauncher.jsx";
import SiteFooter from "../components/SiteFooter.jsx";
import { useAuth } from "../auth/AuthContext.jsx";

const links = [
  { to: "/", label: "Home", icon: House },
  { to: "/help", label: "Help Centre", icon: BookOpen },
];

/** Landing, Help Centre (signed out), sign-in and sign-up pages. */
export default function PublicLayout() {
  const { user } = useAuth();
  const home = user ? (user.kind === "agent" ? "/agent" : "/home") : null;
  const actions = home ? (
    <Link to={home} className="btn btn-primary">Go to my account</Link>
  ) : (
    <>
      <Link to="/signin" className="btn btn-outline">Sign In</Link>
      <Link to="/signup" className="btn btn-primary">Create Account</Link>
    </>
  );

  return (
    <div className="app-shell">
      <header className="navbar">
        <nav className="navbar-inner" aria-label="Main">
          <Link to="/" className="brand">
            <Logo />
            Vaultify
          </Link>
          <div className="nav-links">
            {links.map(({ to, label }) => (
              <NavLink key={to} to={to} end
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                {label}
              </NavLink>
            ))}
          </div>
          <div className="nav-actions">
            <div className="nav-desktop-only">{actions}</div>
            <MobileMenu links={links}>{actions}</MobileMenu>
          </div>
        </nav>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
      <SiteFooter />
      <PennyLauncher />
    </div>
  );
}