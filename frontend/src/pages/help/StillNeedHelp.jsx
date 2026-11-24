import { LifeBuoy, MessageCircle, Ticket } from "lucide-react";
import { Link } from "react-router-dom";
import { openPenny } from "../../helpCategories.js";

/** "Still have a query?": the way from self-help to a person. */
export default function StillNeedHelp({ product }) {
  const ticketLink = product ? `/tickets/new?product=${product}` : "/tickets/new";
  return (
    <section className="still-help card" aria-labelledby="still-help-title">
      <span className="still-help-icon"><LifeBuoy size={28} aria-hidden="true" /></span>
      <div className="still-help-text">
        <h2 id="still-help-title">Still have a query? Need further assistance?</h2>
        <p>
          Ask Penny, our banking assistant, for a quick answer, or raise a support ticket and a
          member of our team will look into your account.
        </p>
      </div>
      <div className="still-help-actions">
        <button type="button" className="btn btn-outline" onClick={openPenny}>
          <MessageCircle size={18} aria-hidden="true" /> Chat with Penny
        </button>
        <Link to={ticketLink} className="btn btn-primary">
          <Ticket size={18} aria-hidden="true" /> Raise a Ticket
        </Link>
      </div>
    </section>
  );
}