import { useEffect } from "react";
import { Link } from "../route";
import type { Failure, StopKind, UploadView } from "./useUpload";

const REASON: Record<string, string> = {
  unsupported_file: "Not a supported image. Use JPEG, PNG, WebP or BMP.",
  name_taken: "This project already has an image with this name.",
  file_too_large: "The file is too large.",
  storage_error: "Gazerbeam could not save the file. Check that there is free space.",
};
const FALLBACK_REASON = "Gazerbeam could not add this file.";

const STOP: Record<StopKind, string> = {
  network: "Cannot reach the server. Check that Gazerbeam is still running.",
  missing: "This project no longer exists.",
  storage: "Gazerbeam cannot write to this project's folder.",
  rejected: "The server did not accept these files.",
  cancelled: "Upload cancelled.",
};

type Props = {
  view: UploadView;
  onCancel: () => void;
  onRetry: () => void;
  onClose: () => void;
};

function Check() {
  return (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}

function FailureList({ failed }: { failed: Failure[] }) {
  return (
    <ul className="upfails">
      {failed.map((f, i) => (
        <li key={i}>
          <b title={f.file}>{f.file || "Unnamed file"}</b>
          <span>{REASON[f.code] ?? FALLBACK_REASON}</span>
        </li>
      ))}
    </ul>
  );
}

export function UploadPanel({ view, onCancel, onRetry, onClose }: Props) {
  const clean = view.phase === "summary" && view.failed.length === 0 && view.stop === null;

  useEffect(() => {
    if (!clean) return;
    const timer = window.setTimeout(onClose, 5000);
    return () => window.clearTimeout(timer);
  }, [clean, onClose]);

  if (view.phase === "idle") return null;

  if (view.phase === "sending") {
    const pct = view.total === 0 ? 0 : Math.round((view.done / view.total) * 100);
    return (
      <div className="uppanel" role="status">
        <div className="uphead">
          <span>{view.cancelling ? "Cancelling…" : "Adding images…"} {view.done} of {view.total}</span>
          <button type="button" className="btn" onClick={onCancel} disabled={view.cancelling}>Cancel</button>
        </div>
        <div className="upbar" role="progressbar" aria-label="Upload progress" aria-valuemin={0} aria-valuemax={view.total} aria-valuenow={view.done}>
          <i style={{ width: `${pct}%` }} />
        </div>
      </div>
    );
  }

  const notAdded = view.failed.length + view.unsent;
  const retriable = view.stop === "network" || view.stop === "cancelled";
  return (
    <div className="uppanel" role="status">
      <div className="uphead">
        <span className={clean ? "upok" : undefined}>
          {clean && <Check />}
          {view.added} added{notAdded > 0 && ` · ${notAdded} not added`}
        </span>
        <button type="button" className="upclose" onClick={onClose} aria-label="Close summary">×</button>
      </div>
      {view.stop && (
        <p className="uperr">
          {STOP[view.stop]}{" "}
          {view.stop === "missing" && <Link to="/">Back to projects</Link>}
          {view.unsent > 0 && <span>{view.unsent} files were not sent.</span>}
        </p>
      )}
      {view.failed.length > 0 && <FailureList failed={view.failed} />}
      {retriable && view.unsent > 0 && (
        <div className="actions"><button type="button" className="btn primary" onClick={onRetry}>Retry</button></div>
      )}
    </div>
  );
}
