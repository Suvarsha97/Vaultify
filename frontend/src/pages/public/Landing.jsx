import {
  ArrowRight,
  BookOpen,
  MailCheck,
  MessageCircle,
  ShieldCheck,
  Ticket,
  UserCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import penny from "../../assets/penny.png";
import { useAuth } from "../../auth/AuthContext.jsx";
import ServiceGrid from "../../components/ServiceGrid.jsx";
import { openPenny } from "../../helpCategories.js";

const features = [
  {
    icon: MessageCircle,
    title: "Penny, your AI assistant",
    text: "Ask banking questions in your own words, any time. Answers come from Vaultify's own policies.",
  },
  {
    icon: BookOpen,
    title: "Help Centre",
    text: "Clear guides and FAQs for cards, payments, accounts, loans, mortgages and investments.",
  },
  {
    icon: Ticket,
    title: "Support tickets",
    text: "Raise an issue, track it, and get an email at every step. A real person approves every reply.",
  },
  {
    icon: ShieldCheck,
    title: "Safe by design",
    text: "Verified accounts, personal details hidden from the AI, and 24x7 fraud protection.",
  },
];

const steps = [
  { icon: MessageCircle, title: "Ask or browse", text: "Chat with Penny or open the Help Centre for an instant answer." },
  { icon: Ticket, title: "Raise a ticket", text: "If you need a person, raise a ticket in a minute, with the product already filled in." },
  { icon: MailCheck, title: "Track and get a reply", text: "Follow it in My Tickets; we email you when there is an update." },
];

export default function Landing() {
  const { user } = useAuth();
  const start = user ? (user.kind === "agent" ? "/agent" : "/home") : "/signup";

  return (
    <div className="landing">
      <section className="hero">
        <div className="hero-text">
          <span className="hero-tag">
            <ShieldCheck size={16} aria-hidden="true" /> Vaultify Bank
          </span>
          <h1>
            Banking support,
            <br />
            made simple <span className="accent">with AI</span>
          </h1>
          <p>
            Get instant answers from Penny, explore our banking services in the Help Centre, or
            raise a ticket and track it until it is resolved.
          </p>
          <div className="hero-actions">
            <Link to={start} className="btn btn-primary btn-lg">
              Get Started <ArrowRight size={18} aria-hidden="true" />
            </Link>
            <button type="button" className="btn btn-outline btn-lg" onClick={openPenny}>
              <MessageCircle size={18} aria-hidden="true" /> Ask Penny
            </button>
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="hero-phone">
            <div className="hero-phone-bank">🏛️</div>
            <div className="hero-phone-line" />
            <div className="hero-phone-line short" />
          </div>
          <div className="hero-card" />
          <div className="hero-shield">
            <ShieldCheck size={44} />
          </div>
          <img src={penny} alt="" className="hero-penny" />
        </div>
      </section>

      <section id="features" aria-labelledby="features-title">
        <h2 id="features-title" className="landing-title">Everything you need, in one place</h2>
        <div className="feature-grid">
          {features.map(({ icon: Icon, title, text }) => (
            <div key={title} className="feature-card">
              <span className="feature-icon"><Icon size={22} aria-hidden="true" /></span>
              <h3>{title}</h3>
              <p>{text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Only for signed-in customers: visitors see the features and how it works. */}
      {user?.kind === "customer" && (
        <section aria-labelledby="services-title">
          <h2 id="services-title" className="landing-title">Banking services we support</h2>
          <p className="landing-subtitle">
            Choose a topic to see what we offer and the answers to common questions.
          </p>
          <ServiceGrid compact />
        </section>
      )}

      <section aria-labelledby="steps-title">
        <h2 id="steps-title" className="landing-title">How it works</h2>
        <ol className="steps">
          {steps.map(({ icon: Icon, title, text }, index) => (
            <li key={title} className="step">
              <span className="step-number">{index + 1}</span>
              <Icon size={24} aria-hidden="true" className="step-icon" />
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="cta-band">
        <div>
          <h2>Ready to get started?</h2>
          <p>Create your account in a minute. Only a Gmail address and a strong password needed.</p>
        </div>
        <div className="cta-actions">
          <Link to={start} className="btn btn-primary btn-lg">
            <UserCheck size={18} aria-hidden="true" /> {user ? "Go to my account" : "Create Account"}
          </Link>
          <Link to="/help" className="btn btn-outline btn-lg">Explore the Help Centre</Link>
        </div>
      </section>

      <section id="help" className="landing-help">
        Vaultify staff? <Link to="/staff/signin">Sign in to Staff Portal</Link>
      </section>
    </div>
  );
}