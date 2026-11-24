import { ArrowRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { categoryStyle } from "../helpCategories.js";
import { Spinner } from "./ui.jsx";

/** The banking services (Cards, Payments, ...): one coloured card each, linking to the Help Centre.
 * Used by the landing page, the customer home page and the Help Centre. */
export default function ServiceGrid({ compact = false }) {
  const [categories, setCategories] = useState(null);

  useEffect(() => {
    api("/help/categories").then(setCategories).catch(() => setCategories([]));
  }, []);

  if (!categories) return <Spinner label="Loading services" />;

  return (
    <div className={`help-grid${compact ? " help-grid-compact" : ""}`}>
      {categories.map((category) => {
        const { icon: Icon, accent } = categoryStyle(category.id);
        return (
          <Link key={category.id} to={`/help/${category.id}`} className="help-card"
            style={{ "--accent": accent }}>
            <span className="help-card-icon"><Icon size={26} aria-hidden="true" /></span>
            <h3>{category.title}</h3>
            <p>{category.tagline}</p>
            <span className="help-card-link">
              {compact ? "Explore" : `${category.faq_count} answers`}{" "}
              <ArrowRight size={16} aria-hidden="true" />
            </span>
          </Link>
        );
      })}
    </div>
  );
}