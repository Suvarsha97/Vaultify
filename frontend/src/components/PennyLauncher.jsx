import { SendHorizontal, Ticket, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import penny from "../assets/penny.png";
import { useAuth } from "../auth/AuthContext.jsx";

const STARTERS = [
  "How do I block my card?",
  "ATM debited money but gave no cash",
  "How do I download my statement?",
  "Where is the nearest branch?",
];

/** Penny, bottom-right on customer and public pages.
 *  Any screen can open her with: window.dispatchEvent(new Event("vaultify:open-penny")) */
export default function PennyLauncher() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const listRef = useRef(null);
  const inputRef = useRef(null);

  const firstName = user?.kind === "customer" ? user.display_name.split(" ")[0] : null;
  const ticketLink = user?.kind === "customer" ? "/tickets/new" : "/signin";

  useEffect(() => {
    const openPenny = () => setOpen(true);
    window.addEventListener("vaultify:open-penny", openPenny);
    return () => window.removeEventListener("vaultify:open-penny", openPenny);
  }, []);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, busy]);

  async function send(message) {
    const clean = message.trim();
    if (!clean || busy) return;
    setText("");
    setMessages((list) => [...list, { from: "me", text: clean }]);
    setBusy(true);
    try {
      const answer = await api("/chat", { method: "POST", body: { message: clean } });
      setMessages((list) => [...list, { from: "penny", ...answer, text: answer.reply }]);
    } catch (err) {
      setMessages((list) => [
        ...list,
        { from: "penny", text: err.message || "Sorry, something went wrong. Please try again.", error: true },
      ]);
    } finally {
      setBusy(false);
    }
  }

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
            <button className="icon-button penny-close" onClick={() => setOpen(false)}
              aria-label="Close chat">
              <X size={18} />
            </button>
          </div>

          <div className="penny-messages" ref={listRef} aria-live="polite">
            <div className="bubble bubble-penny">
              Hi{firstName ? `, ${firstName}` : ""}! 👋 I&apos;m Penny. I can answer questions
              about cards, accounts, loans and payments.
            </div>
            {messages.length === 0 && (
              <div className="penny-starters">
                {STARTERS.map((starter) => (
                  <button key={starter} className="chip" onClick={() => send(starter)}>
                    {starter}
                  </button>
                ))}
              </div>
            )}
            {messages.map((m, index) => (
              <div key={index} className={m.from === "me" ? "bubble-row-me" : undefined}>
                <div className={`bubble ${m.from === "me" ? "bubble-me" : "bubble-penny"}${
                  m.kind === "sensitive" || m.error ? " bubble-warning" : ""}`}>
                  {m.text}
                </div>
                {m.suggest_ticket && (
                  <Link to={ticketLink} className="btn btn-primary bubble-action"
                    onClick={() => setOpen(false)}>
                    <Ticket size={16} aria-hidden="true" />
                    {user?.kind === "customer" ? "Raise a Ticket" : "Sign in to raise a ticket"}
                  </Link>
                )}
              </div>
            ))}
            {busy && (
              <div className="bubble bubble-penny typing" aria-label="Penny is typing">
                <span /><span /><span />
              </div>
            )}
          </div>

          <form className="penny-input"
            onSubmit={(e) => {
              e.preventDefault();
              send(text);
            }}>
            <input ref={inputRef} value={text} maxLength={500} placeholder="Type your question…"
              onChange={(e) => setText(e.target.value)} aria-label="Message to Penny" />
            <button className="icon-button penny-send" disabled={busy || !text.trim()}
              aria-label="Send">
              <SendHorizontal size={18} />
            </button>
          </form>
          <p className="penny-footnote">
            Penny can&apos;t see your account. Never share your OTP, PIN or card number.
          </p>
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