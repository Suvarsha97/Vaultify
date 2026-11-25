import { BookOpen, FileText, LogIn, Megaphone, SendHorizontal, Ticket, UserRound, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import penny from "../assets/penny.png";
import { useAuth } from "../auth/AuthContext.jsx";

const STARTERS = [
  "How do I activate my new card?",
  "My UPI payment failed but money was deducted",
  "What are the home loan interest rates?",
  "How do I open a savings account?",
];
// Signed-in customers can also ask about their own (simulated) account and cards.
const ACCOUNT_STARTERS = [
  "What is my account balance?",
  "Is my debit card active?",
  "What are the benefits of my cards?",
  "What payments are due this week?",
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

  // "Ask Penny about this" (e.g. on an alert): open the chat and send that question.
  const sendRef = useRef(null);
  useEffect(() => {
    const ask = (event) => {
      setOpen(true);
      if (event.detail) sendRef.current?.(event.detail);
    };
    window.addEventListener("vaultify:ask-penny", ask);
    return () => window.removeEventListener("vaultify:ask-penny", ask);
  }, []);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, busy]);

  sendRef.current = (message) => send(message);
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
              Hi{firstName ? `, ${firstName}` : ""}! 👋 I&apos;m Penny. Ask me anything about cards,
              payments, accounts, loans, mortgages or investments. You can type in English or
              Hinglish; I&apos;ll reply in English.
            </div>
            {messages.length === 0 && (
              <div className="penny-starters">
                {(user?.kind === "customer" ? ACCOUNT_STARTERS : STARTERS).map((starter) => (
                  <button key={starter} className="chip" onClick={() => send(starter)}>
                    {starter}
                  </button>
                ))}
              </div>
            )}
            {messages.map((m, index) => (
              <div key={index} className={m.from === "me" ? "bubble-row-me" : undefined}>
                {m.service_update && (
                  <div className="service-update" role="status">
                    <strong><Megaphone size={14} aria-hidden="true" /> Service update</strong>
                    <p>{m.service_update.message}</p>
                  </div>
                )}
                <div className={`bubble ${m.from === "me" ? "bubble-me" : "bubble-penny"}${
                  m.kind === "sensitive" || m.error ? " bubble-warning" : ""}`}>
                  {m.text}
                </div>
                {m.sources?.length > 0 && m.kind === "account_query" && (
                  <p className="penny-source">
                    <UserRound size={13} aria-hidden="true" />
                    From your saved profile (simulated demo data)
                  </p>
                )}
                {m.sources?.length > 0 && m.kind !== "account_query" && (
                  <p className="penny-source">
                    <FileText size={13} aria-hidden="true" />
                    Based on: {m.sources.map((s) => s.title).join(", ")} policy
                  </p>
                )}
                {m.needs_sign_in && (
                  <Link to="/signin" className="btn btn-primary bubble-action"
                    onClick={() => setOpen(false)}>
                    <LogIn size={16} aria-hidden="true" /> Sign in
                  </Link>
                )}
                {m.help_topic && (
                  <Link to={`/help/${m.help_topic.id}`} className="penny-help-link"
                    onClick={() => setOpen(false)}>
                    <BookOpen size={14} aria-hidden="true" /> Read more: {m.help_topic.title} help
                  </Link>
                )}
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
            Penny can read your own saved profile, never anyone else&apos;s. Never share your OTP, PIN or card number.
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