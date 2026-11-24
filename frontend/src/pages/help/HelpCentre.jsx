import { ArrowRight, BookOpen } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { ErrorBanner, PageLoader } from "../../components/ui.jsx";
import { categoryStyle } from "../../helpCategories.js";
import StillNeedHelp from "./StillNeedHelp.jsx";

/** The Help Centre home: one card per banking category. */
export default function HelpCentre() {
  const [categories, setCategories] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api("/help/categories").then(setCategories).catch(setError);
  }, []);

  if (error) return <div className="page"><ErrorBanner error={error} /></div>;
  if (!categories) return <PageLoader />;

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

      <div className="help-grid">
        {categories.map((category) => {
          const { icon: Icon, accent } = categoryStyle(category.id);
          return (
            <Link key={category.id} to={`/help/${category.id}`} className="help-card"
              style={{ "--accent": accent }}>
              <span className="help-card-icon"><Icon size={26} aria-hidden="true" /></span>
              <h2>{category.title}</h2>
              <p>{category.tagline}</p>
              <span className="help-card-link">
                {category.faq_count} answers <ArrowRight size={16} aria-hidden="true" />
              </span>
            </Link>
          );
        })}
      </div>

      <StillNeedHelp />
    </div>
  );
}