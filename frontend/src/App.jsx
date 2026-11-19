import { Routes, Route } from "react-router-dom";
import Navbar from "./components/Navbar.jsx";
import PennyLauncher from "./components/PennyLauncher.jsx";
import SystemCheck from "./pages/SystemCheck.jsx";
import ComingSoon from "./pages/ComingSoon.jsx";

export default function App() {
  return (
    <div className="app-shell">
      <Navbar />
      <main className="app-main">
        <Routes>
          <Route path="/" element={<SystemCheck />} />
          <Route path="/tickets/new" element={<ComingSoon title="Raise a ticket" />} />
          <Route path="/my-tickets" element={<ComingSoon title="My tickets" />} />
          <Route path="/support" element={<ComingSoon title="Support" />} />
          <Route path="*" element={<ComingSoon title="Page not found" />} />
        </Routes>
      </main>
      <PennyLauncher />
    </div>
  );
}