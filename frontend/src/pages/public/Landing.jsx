import { ArrowRight, MessageCircle, Search, ShieldCheck, Ticket } from "lucide-react";
import { Link } from "react-router-dom";
import penny from "../../assets/penny.png";
import { useAuth } from "../../auth/AuthContext.jsx";

const features = [
  {
    icon: Ticket,
    title: "Raise a Ticket",
    text: "Report an issue with your banking services.",
  },
  {
    icon: MessageCircle,
    title: "Chat with Penny",
    text: "Get instant answers to your banking questions.",
  },
  {
    icon: Search,
    title: "Track Your Ticket",
    text: "Check the status of your submitted requests.",
  },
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
          <p>Raise a support ticket or chat with Penny, your 24×7 AI banking assistant.</p>
          <div className="hero-actions">
            <Link to={start} className="btn btn-primary btn-lg">
              Get Started <ArrowRight size={18} aria-hidden="true" />
            </Link>
            <a href="#features" className="btn btn-outline btn-lg">Learn More</a>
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

      <section id="features" className="feature-strip">
        {features.map(({ icon: Icon, title, text }) => (
          <div key={title} className="feature">
            <span className="feature-icon">
              <Icon size={22} aria-hidden="true" />
            </span>
            <div>
              <h3>{title}</h3>
              <p>{text}</p>
            </div>
          </div>
        ))}
      </section>

      <section id="help" className="landing-help">
        Vaultify staff? <Link to="/agent/signin">Sign in to the Support Agent Portal</Link>
      </section>
    </div>
  );
}