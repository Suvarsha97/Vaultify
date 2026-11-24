import { Link, Outlet } from "react-router-dom";
import Logo from "../components/Logo.jsx";
import PennyLauncher from "../components/PennyLauncher.jsx";
import { useAuth } from "../auth/AuthContext.jsx";

/** Landing, sign-in and sign-up pages. */
export default function PublicLayout() {
  const { user } = useAuth();
  const home = user ? (user.kind === "agent" ? "/agent" : "/home") : null;

  return (
    <div className="app-shell">
      <header className="navbar">
        <nav className="navbar-inner" aria-label="Main">
          <Link to="/" className="brand">
            <Logo />
            Vaultify
          </Link>
          <div className="nav-links">
            <Link to="/" className="nav-link">Home</Link>
            <Link to="/help" className="nav-link">Help Centre</Link>
            <a href="/#features" className="nav-link">Support</a>
          </div>
          <div className="nav-actions">
            {home ? (
              <Link to={home} className="btn btn-primary">Go to my account</Link>
            ) : (
              <>
                <Link to="/signin" className="btn btn-outline">Sign In</Link>
                <Link to="/signup" className="btn btn-primary">Create Account</Link>
              </>
            )}
          </div>
        </nav>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
      <PennyLauncher />
    </div>
  );
}