import { PageLoader } from "../components/ui.jsx";
import { useAuth } from "../auth/AuthContext.jsx";
import CustomerLayout from "./CustomerLayout.jsx";
import PublicLayout from "./PublicLayout.jsx";

/** Pages anyone may read (the Help Centre): the customer menu if signed in, else the public one. */
export default function AdaptiveLayout() {
  const { user, loading } = useAuth();
  if (loading) return <PageLoader />;
  return user?.kind === "customer" ? <CustomerLayout /> : <PublicLayout />;
}