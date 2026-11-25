/** Rupees with Indian digit grouping: 2066670.96 -> "₹20,66,670.96" (as Penny writes them). */
export function inr(value) {
  if (value == null || value === "") return "—";
  return `₹${Number(value).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}