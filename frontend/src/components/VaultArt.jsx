import { ShieldCheck } from "lucide-react";

/** The Vaultify illustration from the front page (phone with the bank, a card and the
 * shield), drawn smaller for the customer home page. Decorative only. */
export default function VaultArt() {
  return (
    <div className="vault-art" aria-hidden="true">
      <div className="vault-art-glow" />
      <div className="vault-art-card" />
      <div className="vault-art-phone">
        <div className="vault-art-bank">{"\u{1F3DB}\uFE0F"}</div>
        <div className="vault-art-line" />
        <div className="vault-art-line short" />
      </div>
      <div className="vault-art-shield">
        <ShieldCheck size={26} />
      </div>
      <span className="vault-art-spark one">&#10022;</span>
      <span className="vault-art-spark two">&#10022;</span>
    </div>
  );
}