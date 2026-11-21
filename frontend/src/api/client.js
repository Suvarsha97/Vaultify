// The single place where the React app talks to FastAPI.
// The browser never calls Azure or the database directly: only this API.

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const TOKEN_KEY = "vaultify_token";

// "Remember me" keeps the sign-in after the browser closes (localStorage);
// otherwise it lasts until the tab is closed (sessionStorage).
export const tokenStore = {
  get() {
    return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY);
  },
  set(token, remember) {
    this.clear();
    (remember ? localStorage : sessionStorage).setItem(TOKEN_KEY, token);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(TOKEN_KEY);
  },
};

export class ApiError extends Error {
  constructor(status, message, traceId) {
    super(message);
    this.status = status;
    this.traceId = traceId; // quote this to support when something goes wrong
  }
}

const FRIENDLY = {
  401: "Please sign in again.",
  403: "You do not have access to this.",
  404: "We could not find what you were looking for.",
  409: "This action is not possible right now.",
  413: "That file is too large.",
  415: "That file type is not accepted.",
  500: "Something went wrong on our side. Please try again.",
};

function messageFrom(body, status) {
  const detail = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    // FastAPI validation errors: [{loc: [...], msg: "..."}]
    return detail.map((item) => item.msg.replace(/^Value error, /, "")).join(". ");
  }
  return FRIENDLY[status] || `Request failed (${status}).`;
}

async function send(path, { method = "GET", body, form, signal } = {}) {
  const headers = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload;
  if (form) {
    payload = form; // FormData: the browser sets the multipart header itself
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(`${BASE_URL}${path}`, { method, headers, body: payload, signal });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError(0, "Cannot reach the Vaultify server. Please check your connection.");
  }

  if (!response.ok) {
    const data = await response.json().catch(() => null);
    if (response.status === 401 && token) {
      window.dispatchEvent(new Event("vaultify:signed-out")); // token expired or revoked
    }
    throw new ApiError(
      response.status,
      messageFrom(data ?? {}, response.status),
      data?.trace_id || response.headers.get("X-Trace-Id"),
    );
  }
  return response;
}

/** Call the API and return the JSON body (or null for empty replies). */
export async function api(path, options) {
  const response = await send(path, options);
  if (response.status === 204) return null;
  return response.json();
}

/** Download a protected file (e.g. an attachment) and open it in a new tab. */
export async function openProtectedFile(path) {
  const response = await send(path);
  const url = URL.createObjectURL(await response.blob());
  window.open(url, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}