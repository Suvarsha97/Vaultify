import { UserCheck } from "lucide-react";
import { useNavigate } from "react-router-dom";
import Modal from "./Modal.jsx";

/** The pop-up shown when someone tries to create a second account with the same email. */
export default function AlreadyRegisteredDialog({ email, onClose }) {
  const navigate = useNavigate();
  return (
    <Modal title="Already registered" icon={UserCheck} onClose={onClose}>
      <p>
        An account with <strong>{email}</strong> already exists. Please sign in instead.
      </p>
      <div className="button-row">
        <button className="btn btn-primary" autoFocus
          onClick={() => navigate("/signin", { state: { email } })}>
          Go to Sign In
        </button>
        <button className="btn btn-outline" onClick={onClose}>Use another email</button>
      </div>
    </Modal>
  );
}