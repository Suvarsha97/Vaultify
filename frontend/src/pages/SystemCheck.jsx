import { useEffect, useState } from "react";
import { getHealth } from "../api/client.js";

// Phase 0 smoke test: proves React can reach FastAPI. Replaced by the real home page on Day 3.
export default function SystemCheck() {
  const [state, setState] = useState({ status: "loading", data: null, error: "" });

  const check = () => {
    setState({ status: "loading", data: null, error: "" });
    getHealth()
      .then((data) => setState({ status: "ok", data, error: "" }))
      .catch((err) => setState({ status: "error", data: null, error: err.message }));
  };

  useEffect(check, []);

  return (
    <section className="card" style={{ maxWidth: 560 }}>
      <h1 style={{ marginTop: 0, fontSize: "1.6rem" }}>System check</h1>
      <p style={{ color: "var(--ink-600)" }}>
        This page confirms the React app can talk to the Vaultify API.
      </p>

      {state.status === "loading" && <span className="pill pill-waiting">Checking the API…</span>}

      {state.status === "ok" && (
        <>
          <span className="pill pill-success">API is running</span>
          <p style={{ color: "var(--ink-600)", marginBottom: 0 }}>
            {state.data.service} v{state.data.version} ({state.data.environment})
          </p>
        </>
      )}

      {state.status === "error" && (
        <>
          <span className="pill pill-danger">API not reachable</span>
          <p style={{ color: "var(--ink-600)" }}>
            Start the backend with <code>uvicorn app.main:app --reload</code> inside the backend
            folder, then try again. ({state.error})
          </p>
          <button className="btn btn-outline" onClick={check}>Check again</button>
        </>
      )}
    </section>
  );
}