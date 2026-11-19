import { Link } from "react-router-dom";

export default function ComingSoon({ title }) {
  return (
    <section className="card" style={{ maxWidth: 560 }}>
      <h1 style={{ marginTop: 0, fontSize: "1.6rem" }}>{title}</h1>
      <p style={{ color: "var(--ink-600)" }}>This screen is built later in the plan.</p>
      <Link to="/" className="btn btn-outline">Back to home</Link>
    </section>
  );
}