"""Calibrate the incident similarity threshold for the embedding model in use.

A small labelled set: groups of complaints about the SAME problem (paraphrased the way
customers write: short, informal, Hinglish) plus unrelated ones, each with the product the
customer would pick. For each threshold it measures, over all pairs of tickets (and, when
INCIDENT_SAME_PRODUCT is on, only pairs about the same product can match):
  precision  of the pairs scored as "same problem", how many really are
  recall     of the pairs that really are, how many are scored as "same problem"
and whether each group of 5 would be detected as an incident. A good threshold detects
every group (high recall) while unrelated tickets stay apart (high precision).

Run from the backend folder (AI_PROVIDER=azure in .env uses text-embedding-3-small):
    python -m app.eval.incident_calibration
"""

import itertools

import numpy as np

from app.core.config import get_settings
from app.services.incident_engine import get_embedder

# The product a customer would choose for each group (the Raise a Ticket form asks for it).
GROUP_PRODUCT = {
    "debit_declined": "cards",
    "upi_failed": "payments",
    "atm_no_cash": "accounts",
    "app_login": "accounts",
    "otp_missing": "payments",
}
GROUPS = {
    "debit_declined": [
        "My debit card is getting declined at every shop since morning",
        "Cannot make POS payments with my debit card, it says transaction declined",
        "Debit card not working at stores today, payment fails each time",
        "card payments are failing at the supermarket and petrol pump",
        "mera debit card shop pe decline ho raha hai, kya problem hai",
    ],
    "upi_failed": [
        "UPI payments are failing since an hour, money not going",
        "Unable to send money through UPI, it keeps saying transaction failed",
        "My UPI transfer failed twice today, please check what is wrong",
        "UPI not working, every payment to merchants gets failed",
        "upi se payment nahi ho raha, bar bar fail ho raha hai",
    ],
    "atm_no_cash": [
        "ATM did not give cash but amount debited from my account",
        "Money deducted but the ATM dispensed no notes",
        "Withdrew 5000 at the ATM, got nothing, but balance reduced",
        "ATM transaction failed, cash not received, account debited",
        "atm se paise nahi nikle lekin account se kat gaye",
    ],
    "app_login": [
        "I cannot log in to the mobile banking app, it shows an error",
        "Net banking login is not working since today morning",
        "The Vaultify app keeps saying something went wrong when I sign in",
        "Unable to access my account online, login page gives error",
        "app me login nahi ho raha, error aa raha hai",
    ],
    "otp_missing": [
        "I am not receiving OTP for my online payments",
        "OTP SMS not coming, cannot complete card transactions online",
        "No OTP received for netbanking transfer, tried many times",
        "Online shopping payment stuck because OTP never arrives",
        "OTP nahi aa raha, payment complete nahi ho raha",
    ],
}
UNRELATED = [
    ("What is the interest rate on a home loan?", "mortgages"),
    ("I want to update my address in my account", "accounts"),
    ("How do I download my account statement for last year?", "accounts"),
    ("Please increase my credit card limit", "cards"),
    ("My loan EMI was charged twice this month", "loans"),
    ("I lost my debit card yesterday, please block it", "cards"),
    ("How can I open a fixed deposit?", "investments"),
    ("Charged an annual fee on my credit card, want a waiver", "cards"),
]
THRESHOLDS = [round(0.30 + 0.05 * i, 2) for i in range(13)]  # 0.30 ... 0.90


def main() -> None:
    settings = get_settings()
    embedder = get_embedder()
    texts, labels, products = [], [], []
    for group, items in GROUPS.items():
        texts += items
        labels += [group] * len(items)
        products += [GROUP_PRODUCT[group]] * len(items)
    texts += [text for text, _ in UNRELATED]
    labels += [f"single-{i}" for i in range(len(UNRELATED))]
    products += [product for _, product in UNRELATED]
    vectors = embedder.embed(texts)
    sims = vectors @ vectors.T
    if settings.incident_same_product:  # different products can never match
        mismatch = np.array([[a != b for b in products] for a in products])
        sims = np.where(mismatch, -1.0, sims)

    pairs = list(itertools.combinations(range(len(texts)), 2))
    same = np.array([labels[i] == labels[j] for i, j in pairs])
    scores = np.array([sims[i, j] for i, j in pairs])
    rule = "on" if settings.incident_same_product else "off"
    print(f"Embedding model: {embedder.model_id} · same-product rule: {rule}")
    print(f"Same-problem pairs: mean {scores[same].mean():.2f}, lowest {scores[same].min():.2f}")
    comparable = (~same) & (scores > -1)  # unrelated pairs that the rules could match at all
    if comparable.any():
        print(
            f"Unrelated pairs:    mean {scores[comparable].mean():.2f}, "
            f"highest {scores[comparable].max():.2f}"
            + (" (same product only)" if settings.incident_same_product else "")
        )
    print()
    print("threshold  precision  recall  groups detected (5 similar tickets)")
    best = None
    for threshold in THRESHOLDS:
        predicted = scores >= threshold
        true_pos = int((predicted & same).sum())
        precision = true_pos / predicted.sum() if predicted.sum() else 1.0
        recall = true_pos / same.sum()
        detected = 0
        for group in GROUPS:  # would the 5th ticket see the other 4 (plus itself)?
            idx = [i for i, label in enumerate(labels) if label == group]
            last = idx[-1]
            if sum(sims[last, i] >= threshold for i in idx) >= settings.incident_min_tickets:
                detected += 1
        marker = ""
        if precision >= 0.95 and detected == len(GROUPS) and best is None:
            best = threshold
            marker = "  <- lowest safe choice"
        print(
            f"   {threshold:.2f}      {precision:5.2f}    {recall:5.2f}   "
            f"{detected}/{len(GROUPS)}{marker}"
        )
    print()
    print(f"Current setting: INCIDENT_SIMILARITY={settings.incident_similarity}")
    if best is None:
        print("No threshold detects every group with precision >= 0.95: pick by the table.")
    else:
        # A little above the lowest safe value leaves room for unseen unrelated tickets.
        suggestion = min(round(best + 0.05, 2), THRESHOLDS[-1])
        print(f"Suggested: INCIDENT_SIMILARITY={suggestion} (set it in .env, then restart).")


if __name__ == "__main__":
    main()
