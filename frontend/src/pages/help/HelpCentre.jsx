import { BookOpen } from "lucide-react";
import ServiceGrid from "../../components/ServiceGrid.jsx";
import StillNeedHelp from "./StillNeedHelp.jsx";

/** The Help Centre home: one card per banking category. */
export default function HelpCentre() {
  return (
    <div className="page help-page">
      <header className="help-hero">
        <span className="hero-tag"><BookOpen size={16} aria-hidden="true" /> Help Centre</span>
        <h1>How can we help?</h1>
        <p>
          Explore our banking services, find quick answers to common questions, or get in touch
          with our support team.
        </p>
      </header>

      <h2 className="sr-only">Banking services</h2>
      <ServiceGrid />

      <StillNeedHelp />
    </div>
  );
}