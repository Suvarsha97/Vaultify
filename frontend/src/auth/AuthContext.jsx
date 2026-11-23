import { createContext, useContext, useEffect, useState } from "react";
import { api, tokenStore } from "../api/client.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  // Only show a loading state if there is a saved sign-in to check.
  const [loading, setLoading] = useState(() => Boolean(tokenStore.get()));

  useEffect(() => {
    let cancelled = false;
    if (tokenStore.get()) {
      api("/auth/me")
        .then((me) => !cancelled && setUser(me))
        .catch(() => tokenStore.clear())
        .finally(() => !cancelled && setLoading(false));
    }
    const onSignedOut = () => {
      tokenStore.clear();
      setUser(null);
    };
    window.addEventListener("vaultify:signed-out", onSignedOut);
    return () => {
      cancelled = true;
      window.removeEventListener("vaultify:signed-out", onSignedOut);
    };
  }, []);

  async function signIn(kind, email, password, remember) {
    const path = kind === "agent" ? "/auth/agent/login" : "/auth/login";
    const token = await api(path, { method: "POST", body: { email, password } });
    tokenStore.set(token.access_token, remember);
    const me = await api("/auth/me");
    setUser(me);
    return me;
  }

  /** Step 1 of Create Account: emails a 6-digit code. The customer is NOT signed in yet. */
  async function signUp(fullName, email, password) {
    return api("/auth/signup", {
      method: "POST",
      body: { full_name: fullName, email, password },
    });
  }

  /** Step 2: check the code; on success the account is active and the customer signed in. */
  async function verifyEmail(email, code) {
    const token = await api("/auth/verify-email", { method: "POST", body: { email, code } });
    tokenStore.set(token.access_token, false);
    const me = await api("/auth/me");
    setUser(me);
    return me;
  }

  async function resendCode(email) {
    return api("/auth/resend-code", { method: "POST", body: { email } });
  }

  function signOut() {
    tokenStore.clear();
    setUser(null);
  }

  const value = {
    user,
    loading,
    isStaff: user?.kind === "agent",
    isCustomer: user?.kind === "customer",
    signIn,
    signUp,
    verifyEmail,
    resendCode,
    signOut,
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}