import { CircleCheck, CloudUpload, FileText, Film, Image, X } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "../../api/client.js";
import Modal from "../../components/Modal.jsx";
import { ErrorBanner, Spinner } from "../../components/ui.jsx";
import { MAX_FILES, MAX_UPLOAD_MB, UPLOAD_TYPES, sizeLabel } from "../../constants.js";

const MAX_NOTE = 500;

function fileIcon(name) {
  if (name.toLowerCase().endsWith(".pdf")) return FileText;
  if (name.toLowerCase().endsWith(".mp4")) return Film;
  return Image;
}

/** "Provide Additional Information": a note plus up to 5 files, checked before upload. */
export default function ProvideInfoModal({ ticketId, onClose, onSubmitted }) {
  const [files, setFiles] = useState([]);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef(null);

  function addFiles(list) {
    setProblem("");
    const next = [...files];
    for (const file of list) {
      const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
      if (!UPLOAD_TYPES.includes(extension)) {
        setProblem(`"${file.name}" is not accepted. Use PNG, JPG, PDF, DOC, DOCX, MP3 or MP4.`);
      } else if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
        setProblem(`"${file.name}" is larger than ${MAX_UPLOAD_MB} MB.`);
      } else if (next.length >= MAX_FILES) {
        setProblem(`You can attach up to ${MAX_FILES} files.`);
      } else if (!next.some((f) => f.name === file.name && f.size === file.size)) {
        next.push(file);
      }
    }
    setFiles(next);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const form = new FormData();
    form.append("note", note);
    files.forEach((file) => form.append("files", file));
    setBusy(true);
    setError(null);
    try {
      const updated = await api(`/tickets/${ticketId}/info`, { method: "POST", form });
      setDone(true);
      onSubmitted(updated);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <Modal title="Information Submitted!" icon={CircleCheck} onClose={onClose}>
        <p className="muted">
          Your additional information has been sent to our support team. We&apos;ll review it and
          update your ticket soon.
        </p>
        <button className="btn btn-primary btn-block" onClick={onClose}>Back to my ticket</button>
      </Modal>
    );
  }

  return (
    <Modal
      title="Provide Additional Information"
      subtitle="Requested by our support team"
      icon={CloudUpload}
      onClose={onClose}
      busy={busy}
    >
      <form onSubmit={handleSubmit} className="modal-form">
        <ErrorBanner error={error} />
        <span className="field-label">Upload File(s)</span>
        <button
          type="button"
          className={`dropzone${dragging ? " dropzone-active" : ""}`}
          onClick={() => inputRef.current.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            addFiles(e.dataTransfer.files);
          }}
        >
          <CloudUpload size={30} aria-hidden="true" />
          <span>Drag and drop files here, or click to browse</span>
          <span className="muted small">
            PNG, JPG, PDF, DOC, DOCX, MP3 (audio) and MP4 (video) · max {MAX_UPLOAD_MB} MB per file · up to {MAX_FILES} files
          </span>
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          hidden
          accept={UPLOAD_TYPES.join(",")}
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = ""; // allow choosing the same file again
          }}
        />
        {problem && <p className="field-error">{problem}</p>}

        {files.length > 0 && (
          <ul className="file-list">
            {files.map((file) => {
              const Icon = fileIcon(file.name);
              return (
                <li key={`${file.name}-${file.size}`}>
                  <Icon size={18} aria-hidden="true" />
                  <span className="file-name">{file.name}</span>
                  <span className="muted small">({sizeLabel(file.size)})</span>
                  <button
                    type="button"
                    className="icon-button"
                    onClick={() => setFiles(files.filter((f) => f !== file))}
                    aria-label={`Remove ${file.name}`}
                  >
                    <X size={16} />
                  </button>
                </li>
              );
            })}
          </ul>
        )}

        <label className="field">
          <span className="field-label">Description *</span>
          <span className="field-box field-box-area">
            <textarea
              required
              minLength={5}
              maxLength={MAX_NOTE}
              rows={4}
              placeholder="Describe what you are sharing, e.g. the transaction date, time and ATM location."
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </span>
          <span className="field-counter">{note.length} / {MAX_NOTE}</span>
        </label>

        <div className="button-row">
          <button className="btn btn-primary" disabled={busy}>
            {busy ? <Spinner label="Uploading" /> : "Submit"}
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={busy}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}