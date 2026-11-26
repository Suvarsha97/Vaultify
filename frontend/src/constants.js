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
export const UPLOAD_TYPES = [".png", ".jpg", ".jpeg", ".pdf", ".doc", ".docx", ".mp3", ".mp4"];
export const MAX_UPLOAD_MB = 50;
export const MAX_FILES = 5;

export function sizeLabel(bytes) {
  return bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.ceil(bytes / 1024))} KB`;
}

// Audit trail actions in plain words (History & Audit tab).
export const AUDIT_LABEL = {
  TICKET_CREATED: "Ticket created",
  PII_REDACTED: "Personal data redacted",
  AI_ANALYSIS_COMPLETED: "AI analysis completed",
  AI_RUN_FAILED: "AI run failed",
  PRIORITY_SET: "Priority set by rules",
  PRIORITY_OVERRIDDEN: "Rules overrode the AI's priority",
  DRAFT_GENERATED: "AI draft generated",
  SAFE_ACK_GENERATED: "Safe acknowledgement prepared",
  CONFIDENCE_ASSESSED: "Confidence assessed",
  AGENT_EDITED: "Agent edited the reply",
  PRIORITY_CHANGED_BY_AGENT: "Priority changed by agent",
  INFO_REQUESTED: "More information requested",
  INFO_RECEIVED: "Customer sent more information",
  ATTACHMENT_UPLOADED: "Attachment uploaded",
  APPROVED: "Reply approved and sent",
  REJECTED: "Ticket rejected",
  ESCALATED: "Escalated",
  CLOSED: "Ticket closed",
  ASSIGNED: "Ticket assigned",
  REOPENED: "Reopened by the customer",
  RESOLUTION_CONFIRMED: "Customer confirmed it was solved",
  PROFILE_CREATED: "Customer profile created",
  PROFILE_UPDATED: "Customer profile updated",
  CARD_BLOCKED: "Card blocked",
  CARD_UNBLOCKED: "Card unblocked",
  PAYMENT_OUTCOME_RECORDED: "Payment case outcome recorded",
  INCIDENT_DETECTED: "Incident suspected (similar tickets)",
  INCIDENT_LINKED: "Ticket linked to an incident",
  INCIDENT_CONFIRMED: "Incident confirmed",
  INCIDENT_DISMISSED: "Incident dismissed",
  INCIDENT_RESOLVED: "Incident resolved",
  INCIDENT_RESPONSE_APPROVED: "Incident update approved",
  INCIDENT_BULK_REPLY_SENT: "One reply sent to the incident group",
  KB_SUGGESTION_CREATED: "Suggested for the knowledge base",
  KB_SUGGESTION_PROMOTED: "KB suggestion promoted",
  KB_SUGGESTION_DISCARDED: "KB suggestion discarded",
};

export const PRIORITIES = ["P1", "P2", "P3", "P4"];

// Specialist queues for escalated tickets (kept in step with SpecialistQueue in the backend).
export const SPECIALIST_QUEUES = [
  ["fraud_disputes", "Fraud & Disputes"],
  ["cards_payments", "Cards & Payments"],
  ["lending", "Loans & Mortgages"],
  ["accounts_investments", "Accounts & Investments"],
];
export const queueLabel = (value) =>
  SPECIALIST_QUEUES.find(([key]) => key === value)?.[1] || value;

export const humanize = (value) =>
  value ? value.replaceAll("_", " ").replace(/^\w/, (c) => c.toUpperCase()) : "—";CDATASection.apply


// Accounts must use one of these email domains (kept in step with ALLOWED_EMAIL_DOMAINS).
export const ALLOWED_EMAIL_DOMAINS = ["gmail.com"];

/** True only for the API's "wrong email domain" answer (422), never for a wrong password. */
export const isDomainError = (err) =>
  err?.status === 422 && /address ending in/i.test(err?.message || "");

// Why an admin blocks a card (the server checks the same list).
export const BLOCK_REASONS = [
  ["lost", "Lost"],
  ["stolen", "Stolen"],
  ["fraud_suspected", "Fraud suspected"],
  ["customer_request", "Customer request"],
  ["other", "Other"],
];

export const isAllowedEmail = (email) =>
  ALLOWED_EMAIL_DOMAINS.includes(email.trim().split("@").pop().toLowerCase());