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

  async function signUp(fullName, email, password) {
    const token = await api("/auth/signup", {
      method: "POST",
      body: { full_name: fullName, email, password },
    });
    tokenStore.set(token.access_token, false);
    const me = await api("/auth/me");
    setUser(me);
    return me;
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
    signOut,
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}