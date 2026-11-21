// Labels shared by several screens. The values match the API's Product enum.
export const PRODUCTS = [
  { value: "cards", label: "Debit / Credit Card" },
  { value: "accounts", label: "Accounts" },
  { value: "loans", label: "Loans" },
  { value: "mortgages", label: "Mortgages / Home Loans" },
  { value: "payments", label: "Payments & Transfers" },
  { value: "investments", label: "Investments" },
  { value: "other", label: "Other" },
];

export const productLabel = (value) =>
  PRODUCTS.find((product) => product.value === value)?.label || value;

// Upload rules, kept in step with backend/app/services/storage.py.
export const UPLOAD_TYPES = [".png", ".jpg", ".jpeg", ".pdf", ".mp4"];
export const MAX_UPLOAD_MB = 50;
export const MAX_FILES = 5;

export function sizeLabel(bytes) {
  return bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.ceil(bytes / 1024))} KB`;
}