import { useEffect, useState } from "react";
import penny from "../assets/penny.png";

// The floating Penny button. The real chat arrives in Part 7.
// Any screen can open Penny with: window.dispatchEvent(new Event("vaultify:open-penny"))
export default function PennyLauncher() {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const openPenny = () => setOpen(true);
    window.addEventListener("vaultify:open-penny", openPenny);
    return () => window.removeEventListener("vaultify:open-penny", openPenny);
  }, []);

  return (
    <>
      {open && (
        <section className="penny-panel" aria-label="Chat with Penny">
          <div className="penny-header">
            <img src={penny} alt="" />
            <div>
              <div className="penny-name">Penny</div>
              <div className="penny-tagline">Making banking feel easy.</div>
            </div>
          </div>
          <div className="penny-body">
            Hi, I'm Penny! I can answer questions about cards, accounts, loans and payments.
          </div>
        </section>
      )}
      <div className="penny-launcher">
        {!open && <span className="penny-bubble">Chat with Penny ✨</span>}
        <button
          className="penny-button"
          onClick={() => setOpen((value) => !value)}
          aria-expanded={open}
          aria-label={open ? "Close chat with Penny" : "Open chat with Penny"}
        >
          <img src={penny} alt="" />
        </button>
      </div>
    </>
  );
}