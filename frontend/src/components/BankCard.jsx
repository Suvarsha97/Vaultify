/** A card drawn like a real one, but with only the last 4 digits (nothing else exists).
 * Used on My Profile and in the "My cards" panel on the customer home page. */
export default function BankCard({ card }) {
  return (
    <div className={`bank-card bank-card-${card.tier}`}>
      <div className="bank-card-top">
        <span className="bank-card-bank">Vaultify</span>
        <span className="bank-card-kind">{card.kind === "credit" ? "Credit" : "Debit"}</span>
      </div>
      <div className="bank-card-number">{card.masked_number}</div>
      <div className="bank-card-bottom">
        <div>
          <span className="bank-card-label">Card holder</span>
          <span>{card.cardholder_name}</span>
        </div>
        <div>
          <span className="bank-card-label">Valid thru</span>
          <span>{card.expiry}</span>
        </div>
        <span className="bank-card-network">{card.network.toUpperCase()}</span>
      </div>
    </div>
  );
}