import { X } from "lucide-react";
import { useEffect } from "react";

/** A centred dialog. Closes on Escape or the X button (unless busy). */
export default function Modal({ title, subtitle, icon: Icon, onClose, busy = false, children }) {
  useEffect(() => {
    const onKey = (event) => event.key === "Escape" && !busy && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden"; // stop the page scrolling behind the dialog
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [busy, onClose]);

  return (
    <div className="modal-backdrop" onMouseDown={() => !busy && onClose()}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="modal-header">
          {Icon && (
            <span className="modal-icon">
              <Icon size={22} aria-hidden="true" />
            </span>
          )}
          <div>
            <h2 id="modal-title">{title}</h2>
            {subtitle && <p className="muted">{subtitle}</p>}
          </div>
          <button className="icon-button modal-close" onClick={onClose} disabled={busy}
            aria-label="Close">
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}