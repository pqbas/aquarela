import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from "react";
import { ApiError, createProject, type ProjectType } from "./api";
import { navigate } from "./route";
import { TYPE_ORDER, TYPES } from "./ProjectType";

type Failure = { kind: "taken"; name: string } | { kind: "storage" } | { kind: "network" };

const STORAGE = "Telescope could not create the project's folder. Check that there is free space and try again.";
const UNREACHABLE = "Cannot reach the server. Check that Telescope is still running.";

export function NewProject({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [type, setType] = useState<ProjectType>("detection");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (!d.open) d.showModal();
    input.current?.focus();
    return () => d.close();
  }, []);

  const trimmed = name.trim();
  const canCreate = trimmed !== "" && !busy;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canCreate) return;
    setBusy(true);
    setFailure(null);
    try {
      const created = await createProject(trimmed, type);
      navigate(`/projects/${created.id}`);
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.code === "name_taken") setFailure({ kind: "taken", name: trimmed });
      else if (err instanceof ApiError && err.code === "storage_error") setFailure({ kind: "storage" });
      else setFailure({ kind: "network" });
      requestAnimationFrame(() => input.current?.focus());
    }
  };

  const onBackdrop = (e: MouseEvent<HTMLDialogElement>) => {
    if (e.target === e.currentTarget && !busy) onClose();
  };

  return (
    <dialog
      ref={dialog}
      className="modal"
      aria-labelledby="np-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
      onMouseDown={onBackdrop}
    >
      <form onSubmit={submit} noValidate>
        <fieldset disabled={busy}>
          <h2 id="np-title">New project</h2>

          <div className="fld">
            <label htmlFor="np-name">Project name</label>
            <input
              ref={input}
              id="np-name"
              type="text"
              autoComplete="off"
              placeholder="e.g. Street scenes"
              value={name}
              aria-invalid={failure?.kind === "taken"}
              aria-describedby={failure?.kind === "taken" ? "np-name-error" : undefined}
              onChange={(e) => {
                setName(e.target.value);
                if (failure?.kind === "taken") setFailure(null);
              }}
            />
            {failure?.kind === "taken" && (
              <p id="np-name-error" className="err" role="alert">A project named "{failure.name}" already exists.</p>
            )}
          </div>

          <div className="fld" role="radiogroup" aria-labelledby="np-type">
            <span id="np-type" className="lbl">Project type</span>
            <div className="types">
              {TYPE_ORDER.map((t) => (
                <label key={t} className={`type${type === t ? " on" : ""}`}>
                  <input type="radio" name="np-type" value={t} aria-label={TYPES[t].name} checked={type === t} onChange={() => setType(t)} />
                  <span className="tic">{TYPES[t].icon}</span>
                  <b>{TYPES[t].name}</b>
                  <span className="tline">{TYPES[t].line}</span>
                  {type === t && (
                    <svg className="tick" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" aria-hidden="true"><path d="M5 12l5 5 9-10" /></svg>
                  )}
                </label>
              ))}
            </div>
            <p className="hint">The type can't be changed later.</p>
          </div>

          {failure?.kind === "storage" && <p className="err" role="alert">{STORAGE}</p>}
          {failure?.kind === "network" && <p className="err" role="alert">{UNREACHABLE}</p>}

          <div className="actions">
            <button type="button" className="btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn primary" disabled={!canCreate}>
              {busy && <i className="spin" aria-hidden="true" />}
              {busy ? "Creating…" : "Create project"}
            </button>
          </div>
        </fieldset>
      </form>
    </dialog>
  );
}
