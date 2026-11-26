import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext.jsx";
import RequireAuth from "./auth/RequireAuth.jsx";
import AdaptiveLayout from "./layouts/AdaptiveLayout.jsx";
import CustomerLayout from "./layouts/CustomerLayout.jsx";
import PublicLayout from "./layouts/PublicLayout.jsx";
import NotFound from "./pages/NotFound.jsx";
import AdminOnly from "./pages/admin/AdminOnly.jsx";
import CustomerHome from "./pages/customer/CustomerHome.jsx";
import MyProfile from "./pages/customer/MyProfile.jsx";
import Notifications from "./pages/customer/Notifications.jsx";
import MyTickets from "./pages/customer/MyTickets.jsx";
import RaiseTicket from "./pages/customer/RaiseTicket.jsx";
import TicketDetail from "./pages/customer/TicketDetail.jsx";
import HelpCategory from "./pages/help/HelpCategory.jsx";
import HelpCentre from "./pages/help/HelpCentre.jsx";
import StaffSignIn from "./pages/public/StaffSignIn.jsx";
import Landing from "./pages/public/Landing.jsx";
import SignIn from "./pages/public/SignIn.jsx";
import SignUp from "./pages/public/SignUp.jsx";
import VerifyEmail from "./pages/public/VerifyEmail.jsx";
import ForgotPassword from "./pages/public/ForgotPassword.jsx";
import ResetPassword from "./pages/public/ResetPassword.jsx";
import { PageLoader } from "./components/ui.jsx";

// The Staff Portal loads only when a staff member opens it: a much smaller app for customers.
const AgentLayout = lazy(() => import("./layouts/AgentLayout.jsx"));
const AgentDashboard = lazy(() => import("./pages/agent/AgentDashboard.jsx"));
const IncidentGroup = lazy(() => import("./pages/agent/IncidentGroup.jsx"));
const IncidentGroups = lazy(() => import("./pages/agent/IncidentGroups.jsx"));
const KbSuggestions = lazy(() => import("./pages/agent/KbSuggestions.jsx"));
const Observability = lazy(() => import("./pages/agent/Observability.jsx"));
const TicketQueue = lazy(() => import("./pages/agent/TicketQueue.jsx"));
const TicketReview = lazy(() => import("./pages/agent/TicketReview.jsx"));
const TraceExplorer = lazy(() => import("./pages/agent/TraceExplorer.jsx"));
const AdminHome = lazy(() => import("./pages/admin/AdminHome.jsx"));
const AssignmentBoard = lazy(() => import("./pages/admin/AssignmentBoard.jsx"));
const CustomerDetail = lazy(() => import("./pages/admin/CustomerDetail.jsx"));
const Customers = lazy(() => import("./pages/admin/Customers.jsx"));
const IncidentDetail = lazy(() => import("./pages/admin/IncidentDetail.jsx"));
const Incidents = lazy(() => import("./pages/admin/Incidents.jsx"));
const PaymentCases = lazy(() => import("./pages/admin/PaymentCases.jsx"));
const Analytics = lazy(() => import("./pages/admin/Analytics.jsx"));
const AuditLog = lazy(() => import("./pages/admin/AuditLog.jsx"));
const SecurityEvents = lazy(() => import("./pages/admin/SecurityEvents.jsx"));
const StaffAdmin = lazy(() => import("./pages/admin/StaffAdmin.jsx"));

export default function App() {
  return (
    <AuthProvider>
      <Suspense fallback={<PageLoader />}>
      <Routes>
        {/* Anyone */}
        <Route element={<PublicLayout />}>
          <Route path="/" element={<Landing />} />
          <Route path="/signin" element={<SignIn />} />
          <Route path="/signup" element={<SignUp />} />
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/staff/signin" element={<StaffSignIn />} />
          {/* The old address still works (bookmarks, earlier emails). */}
          <Route path="/agent/signin" element={<Navigate to="/staff/signin" replace />} />
          <Route path="/agent/forgot-password" element={<ForgotPassword staff />} />
          <Route path="/agent/reset-password" element={<ResetPassword staff />} />
        </Route>

        {/* Anyone: the customer menu when signed in, the public one otherwise */}
        <Route element={<AdaptiveLayout />}>
          <Route path="/help" element={<HelpCentre />} />
          <Route path="/help/:categoryId" element={<HelpCategory />} />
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
          <Route path="/tickets/new" element={<RaiseTicket />} />
          <Route path="/my-tickets" element={<MyTickets />} />
          <Route path="/profile" element={<MyProfile />} />
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/my-tickets/:ticketId" element={<TicketDetail />} />
          <Route path="/support" element={<Navigate to="/help" replace />} />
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
          <Route index element={<AgentDashboard />} />
          <Route path="queue" element={<TicketQueue />} />
          <Route path="incident-groups" element={<IncidentGroups />} />
          <Route path="incident-groups/:incidentId" element={<IncidentGroup />} />
          <Route path="tickets/:ticketId" element={<TicketReview />} />
          <Route path="kb" element={<KbSuggestions />} />
          <Route path="observability" element={<Observability />} />
          <Route path="traces" element={<TraceExplorer />} />
          <Route path="admin" element={<AdminOnly><AdminHome /></AdminOnly>} />
          <Route path="admin/staff" element={<AdminOnly><StaffAdmin /></AdminOnly>} />
          <Route path="admin/customers" element={<AdminOnly><Customers /></AdminOnly>} />
          <Route path="admin/customers/:customerId" element={<AdminOnly><CustomerDetail /></AdminOnly>} />
          <Route path="admin/payment-cases" element={<AdminOnly><PaymentCases /></AdminOnly>} />
          <Route path="admin/incidents"
            element={<AdminOnly roles={["admin", "lead"]}><Incidents /></AdminOnly>} />
          <Route path="admin/incidents/:incidentId"
            element={<AdminOnly roles={["admin", "lead"]}><IncidentDetail /></AdminOnly>} />
          <Route path="admin/assignments"
            element={<AdminOnly roles={["admin", "lead"]}><AssignmentBoard /></AdminOnly>} />
          <Route path="admin/audit" element={<AdminOnly><AuditLog /></AdminOnly>} />
          <Route path="admin/security" element={<AdminOnly><SecurityEvents /></AdminOnly>} />
          <Route path="admin/analytics" element={<AdminOnly><Analytics /></AdminOnly>} />
        </Route>

        <Route path="/index.html" element={<Navigate to="/" replace />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      </Suspense>
    </AuthProvider>
  );
}