import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext.jsx";
import RequireAuth from "./auth/RequireAuth.jsx";
import AgentLayout from "./layouts/AgentLayout.jsx";
import CustomerLayout from "./layouts/CustomerLayout.jsx";
import PublicLayout from "./layouts/PublicLayout.jsx";
import ComingSoon from "./pages/ComingSoon.jsx";
import NotFound from "./pages/NotFound.jsx";
import CustomerHome from "./pages/customer/CustomerHome.jsx";
import AgentSignIn from "./pages/public/AgentSignIn.jsx";
import Landing from "./pages/public/Landing.jsx";
import SignIn from "./pages/public/SignIn.jsx";
import SignUp from "./pages/public/SignUp.jsx";

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        {/* Anyone */}
        <Route element={<PublicLayout />}>
          <Route path="/" element={<Landing />} />
          <Route path="/signin" element={<SignIn />} />
          <Route path="/signup" element={<SignUp />} />
          <Route path="/agent/signin" element={<AgentSignIn />} />
        </Route>

        {/* Signed-in customers */}
        <Route
          element={
            <RequireAuth role="customer">
              <CustomerLayout />
            </RequireAuth>
          }
        >
          <Route path="/home" element={<CustomerHome />} />
          <Route path="/tickets/new" element={<ComingSoon title="Raise a ticket" part="Part 6B" />} />
          <Route path="/my-tickets" element={<ComingSoon title="My Tickets" part="Part 6B" />} />
          <Route path="/my-tickets/:ticketId" element={<ComingSoon title="Ticket" part="Part 6B" />} />
          <Route path="/support" element={<ComingSoon title="Support" part="Part 6B" />} />
        </Route>

        {/* Signed-in support staff */}
        <Route
          path="/agent"
          element={
            <RequireAuth role="staff">
              <AgentLayout />
            </RequireAuth>
          }
        >
          <Route index element={<ComingSoon title="Dashboard" part="Part 6C" />} />
          <Route path="queue" element={<ComingSoon title="Ticket Queue" part="Part 6C" />} />
          <Route path="tickets/:ticketId" element={<ComingSoon title="Review" part="Part 6C" />} />
          <Route path="kb" element={<ComingSoon title="KB Suggestions" part="Part 6C" />} />
          <Route path="observability" element={<ComingSoon title="Observability" part="Part 6D" />} />
          <Route path="traces" element={<ComingSoon title="Trace Explorer" part="Part 6D" />} />
        </Route>

        <Route path="/index.html" element={<Navigate to="/" replace />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AuthProvider>
  );
}