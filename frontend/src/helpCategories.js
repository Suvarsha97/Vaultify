// How each Help Centre category looks (the content itself comes from the API).
import {
  ArrowLeftRight,
  CreditCard,
  HandCoins,
  House,
  Landmark,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";

export const HELP_CATEGORIES = {
  cards: { icon: CreditCard, accent: "#5b3fe4", short: "Cards" },
  payments: { icon: ArrowLeftRight, accent: "#0f9d8a", short: "Payments" },
  accounts: { icon: Landmark, accent: "#2563eb", short: "Accounts" },
  loans: { icon: HandCoins, accent: "#d97706", short: "Loans" },
  mortgages: { icon: House, accent: "#16a34a", short: "Mortgages" },
  investments: { icon: TrendingUp, accent: "#db2777", short: "Investments" },
  security: { icon: ShieldCheck, accent: "#dc2626", short: "Security & Fraud" },
};

export const categoryStyle = (id) => HELP_CATEGORIES[id] || HELP_CATEGORIES.cards;

/** Opens Penny's chat window (PennyLauncher listens for this event). */
export const openPenny = () => window.dispatchEvent(new Event("vaultify:open-penny"));