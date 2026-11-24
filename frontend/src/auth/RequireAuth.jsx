import { Navigate, useLocation } from "react-router-dom";
import { PageLoader } from "../components/ui.jsx";
import { useAuth } from "./AuthContext.jsx";

/** Only let the right kind of signed-in user through: role is "customer" or "staff". */
export default function RequireAuth({ role, children }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <PageLoader />;
  if (!user) {
    const signIn = role === "staff" ? "/agent/signin" : "/signin";
    return <Navigate to={signIn} replace state={{ from: location.pathname + location.search }} />;
  }
  if (role === "staff" && user.kind !== "agent") return <Navigate to="/home" replace />;
  if (role === "customer" && user.kind !== "customer") return <Navigate to="/agent" replace />;
  return children;
}