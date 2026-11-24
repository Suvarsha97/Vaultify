import { Phone, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import Logo from "./Logo.jsx";

/** The footer on customer and public pages: services, help and the 24x7 numbers. */
export default function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <div className="site-footer-brand">
          <span className="brand"><Logo /> Vaultify</span>
          <p>AI-powered banking support, with a human in the loop.</p>
        </div>
        <nav aria-label="Services">
          <h2>Services</h2>
          <Link to="/help/cards">Cards</Link>
          <Link to="/help/payments">Payments</Link>
          <Link to="/help/accounts">Accounts</Link>
          <Link to="/help/loans">Loans</Link>
          <Link to="/help/mortgages">Mortgages</Link>
          <Link to="/help/investments">Investments</Link>
        </nav>
        <nav aria-label="Help">
          <h2>Help</h2>
          <Link to="/help">Help Centre</Link>
          <Link to="/help/security">Security &amp; Fraud</Link>
          <Link to="/tickets/new">Raise a Ticket</Link>
          <Link to="/my-tickets">Track my tickets</Link>
        </nav>
        <div>
          <h2>24x7 helplines</h2>
          <p><Phone size={15} aria-hidden="true" /> Customer care 1800-000-1000</p>
          <p><ShieldAlert size={15} aria-hidden="true" /> Fraud 1800-000-1234</p>
          <p className="site-footer-note">
            Vaultify will never ask for your OTP, PIN, CVV or password.
          </p>
        </div>
      </div>
      <p className="site-footer-legal">
        Vaultify is a fictional bank built for a capstone project. All data is synthetic.
      </p>
    </footer>
  );
}