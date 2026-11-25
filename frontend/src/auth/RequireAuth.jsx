import { Navigate, useLocation } from "react-router-dom";
import { PageLoader } from "../components/ui.jsx";
import { useAuth } from "./AuthContext.jsx";

/** Only let the right kind of signed-in user through: role is "customer" or "staff".
 * (This only steers people to the right pages; the server enforces every role.) */
export default function RequireAuth({ role, children }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <PageLoader />;
  if (!user) {
    const signIn = role === "staff" ? "/staff/signin" : "/signin";
    return <Navigate to={signIn} replace state={{ from: location.pathname + location.search }} />;
  }
  if (role === "staff" && user.kind !== "agent") return <Navigate to="/home" replace />;
  if (role === "customer" && user.kind !== "customer") {
    // Staff never see customer pages: admins go to the Admin Portal, others to the Agent Console.
    return <Navigate to={user.role === "admin" ? "/agent/admin" : "/agent"} replace />;
  }
  return children;
}