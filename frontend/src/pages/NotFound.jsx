import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui.jsx";

export default function NotFound() {
  return (
    <div className="card" style={{ maxWidth: 560, margin: "40px auto" }}>
      <EmptyState title="Page not found">
        The page you are looking for does not exist. <Link to="/">Go to the home page</Link>
      </EmptyState>
    </div>
  );
}