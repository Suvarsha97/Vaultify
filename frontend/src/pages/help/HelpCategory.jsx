import { ChevronDown, ChevronRight, FileText, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client.js";
import { EmptyState, ErrorBanner, PageLoader } from "../../components/ui.jsx";
import { HELP_CATEGORIES, categoryStyle } from "../../helpCategories.js";
import NotFound from "../NotFound.jsx";
import StillNeedHelp from "./StillNeedHelp.jsx";

/** One category (Cards, Payments, ...): services, FAQs, and the way to raise a ticket. */
export default function HelpCategory() {
  const { categoryId } = useParams();
  const [loaded, setLoaded] = useState({ id: null, category: null, error: null });
  const [search, setSearch] = useState({ id: null, text: "" });

  useEffect(() => {
    let current = true; // ignore a slow answer for a category we already left
    api(`/help/categories/${categoryId}`)
      .then((data) => current && setLoaded({ id: categoryId, category: data, error: null }))
      .catch((err) => current && setLoaded({ id: categoryId, category: null, error: err }));
    return () => { current = false; };
  }, [categoryId]);

  // Another category in the address bar: show it loading, with an empty search box.
  const category = loaded.id === categoryId ? loaded.category : null;
  const error = loaded.id === categoryId ? loaded.error : null;
  const filter = search.id === categoryId ? search.text : "";
  const setFilter = (text) => setSearch({ id: categoryId, text });

  const faqs = useMemo(() => {
    const words = filter.toLowerCase().split(/\s+/).filter(Boolean);
    if (!category) return [];
    return category.faqs.filter((faq) => {
      const text = `${faq.question} ${faq.answer}`.toLowerCase();
      return words.every((word) => text.includes(word));
    });
  }, [category, filter]);

  if (error?.status === 404) return <NotFound />;
  if (error) return <div className="page"><ErrorBanner error={error} /></div>;
  if (!category) return <PageLoader />;

  const { icon: Icon, accent } = categoryStyle(category.id);

  return (
    <div className="page help-page" style={{ "--accent": accent }}>
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/help">Help Centre</Link>
        <ChevronRight size={14} aria-hidden="true" />
        <span aria-current="page">{category.title}</span>
      </nav>

      <header className="help-category-hero">
        <span className="help-category-icon"><Icon size={34} aria-hidden="true" /></span>
        <div>
          <h1>{category.title}</h1>
          <p className="help-tagline">{category.tagline}</p>
          <p>{category.intro}</p>
        </div>
      </header>

      <section aria-labelledby="services-title">
        <h2 id="services-title" className="section-title">What we offer</h2>
        <div className="service-grid">
          {category.services.map((service) => (
            <div key={service.name} className="service-card card">
              <h3>{service.name}</h3>
              <p>{service.description}</p>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="faq-title">
        <div className="faq-header">
          <h2 id="faq-title" className="section-title">Frequently asked questions</h2>
          <label className="faq-search">
            <Search size={16} aria-hidden="true" />
            <input value={filter} onChange={(e) => setFilter(e.target.value)}
              placeholder={`Search ${category.title.toLowerCase()} questions`}
              aria-label="Search these questions" />
          </label>
        </div>
        {faqs.length === 0 ? (
          <EmptyState icon={Search} title="No matching questions">
            Try other words, or ask Penny below.
          </EmptyState>
        ) : (
          <div className="faq-list">
            {faqs.map((faq) => (
              <details key={faq.question} className="faq-item">
                <summary>
                  <span>{faq.question}</span>
                  <ChevronDown size={18} aria-hidden="true" className="faq-chevron" />
                </summary>
                <div className="faq-answer">
                  <p>{faq.answer}</p>
                  <p className="faq-source">
                    <FileText size={14} aria-hidden="true" /> Source:{" "}
                    {faq.sources.map((s) => s.title).join(", ")} policy
                  </p>
                </div>
              </details>
            ))}
          </div>
        )}
      </section>

      <StillNeedHelp product={category.product} />

      <section aria-labelledby="other-topics-title">
        <h2 id="other-topics-title" className="section-title">Explore other topics</h2>
        <div className="topic-chips">
          {Object.entries(HELP_CATEGORIES)
            .filter(([id]) => id !== category.id)
            .map(([id, { icon: TopicIcon, accent: topicAccent, short }]) => (
              <Link key={id} to={`/help/${id}`} className="topic-chip"
                style={{ "--accent": topicAccent }}>
                <TopicIcon size={16} aria-hidden="true" /> {short}
              </Link>
            ))}
        </div>
      </section>
    </div>
  );
}