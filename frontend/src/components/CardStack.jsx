/** The customer's cards as a fanned stack (home page): the selected card in front, the
 * next two peeking out behind it. Only the last 4 digits exist, so only those are shown. */

function NetworkMark({ network }) {
  if (network === "mastercard") {
    return (
      <span className="stack-mc" aria-label="Mastercard">
        <span /><span />
      </span>
    );
  }
  return <span className="stack-network">{network === "rupay" ? "RuPay" : "VISA"}</span>;
}

export default function CardStack({ cards, index }) {
  const visible = cards.map((_, i) => cards[(index + i) % cards.length]).slice(0, 3);
  // Drawn back to front, so the selected card is on top.
  return (
    <div className={`card-stack card-stack-${visible.length}`}>
      {[...visible].reverse().map((card) => {
        const position = visible.indexOf(card);
        return (
          <div key={card.card_id}
            className={`stack-card stack-pos-${position} stack-tier-${card.tier}`}
            aria-hidden={position > 0}>
            <div className="stack-card-top">
              <NetworkMark network={card.network} />
              <span className="stack-bank">Vaultify</span>
            </div>
            {position === 0 && (
              <div className="stack-glass">
                <div className="stack-number">{card.masked_number}</div>
                <div className="stack-glass-foot">
                  <span>{card.expiry}</span>
                  <span className="stack-kind">{card.kind === "credit" ? "Credit" : "Debit"}</span>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}