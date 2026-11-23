import { MailWarning } from "lucide-react";
import Modal from "./Modal.jsx";
import { ALLOWED_EMAIL_DOMAINS } from "../constants.js";

/** The pop-up shown when someone uses an email that is not on an allowed domain. */
export default function InvalidEmailDialog({ onClose }) {
  const domains = ALLOWED_EMAIL_DOMAINS.map((d) => `@${d}`).join(" or ");
  return (
    <Modal title="Invalid email" icon={MailWarning} onClose={onClose}>
      <p>
        Vaultify accounts use Gmail addresses. Please enter an email ending in{" "}
        <strong>{domains}</strong>.
      </p>
      <button className="btn btn-primary btn-block" onClick={onClose} autoFocus>
        OK, I&apos;ll fix it
      </button>
    </Modal>
  );
}