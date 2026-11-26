import { Clock, Headphones, Lock, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext.jsx";
import { HELP_CATEGORIES, openPenny } from "../helpCategories.js";
import Logo from "./Logo.jsx";

/** The footer on public and customer pages (the Staff Portal has its own layout).
 * Contact details are the fictional ones from policy page KB-POL-CONTACT-01. */
export default function SiteFooter() {
  const { user } = useAuth();
  const customer = user?.kind === "customer";
  const year = new Date().getFullYear();

  return (
    <footer className="vf-footer">
      <div className="vf-footer-inner">
        <div className="vf-footer-brand">
          <Link to={customer ? "/home" : "/"} className="vf-footer-logo">
            <Logo size={28} /> Vaultify
          </Link>
          <p className="vf-footer-tagline">Making banking feel easy.</p>
          <p>
            AI-powered banking support with a human in the loop: Penny answers instantly, and a
            real person approves every ticket reply.
          </p>
          <p className="vf-footer-safety">
            <Lock size={16} aria-hidden="true" />
            Vaultify will never ask for your OTP, PIN, CVV or password.
          </p>
        </div>

        <nav className="vf-footer-col" aria-label="Banking services">
          <h2>Banking</h2>
          {Object.entries(HELP_CATEGORIES).map(([id, { short }]) => (
            <Link key={id} to={`/help/${id}`}>{short}</Link>
          ))}
        </nav>

        <nav className="vf-footer-col" aria-label="Support">
          <h2>Support</h2>
          <Link to="/help">Help Centre</Link>
          <button type="button" className="vf-footer-link" onClick={openPenny}>Ask Penny</button>
          {customer ? (
            <>
              <Link to="/tickets/new">Raise a Ticket</Link>
              <Link to="/my-tickets">My Tickets</Link>
              <Link to="/profile">My Profile</Link>
            </>
          ) : (
            <>
              <Link to="/signin">Sign In</Link>
              <Link to="/signup">Create Account</Link>
            </>
          )}
        </nav>

        <div className="vf-footer-col">
          <h2>Contact us</h2>
          <p><Headphones size={16} aria-hidden="true" /> Customer care <strong>1800-000-1000</strong></p>
          <p><ShieldAlert size={16} aria-hidden="true" /> Fraud helpline <strong>1800-000-1234</strong></p>
          <p><Clock size={16} aria-hidden="true" /> Both lines are free and open 24x7</p>
          <p className="vf-footer-muted">Branches: Mon-Sat, 10 am - 4 pm (closed 2nd and 4th Saturdays)</p>
        </div>
      </div>

      <div className="vf-footer-bottom">
        <span>
          &copy; {year} Vaultify. A fictional bank built for an applied-AI capstone; all data is
          simulated.
        </span>
        {!customer && <Link to="/staff/signin">Staff Portal</Link>}
      </div>
    </footer>
  );
}