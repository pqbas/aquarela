import { useCallback, useEffect, useRef, useState, type FormEvent, type PointerEvent } from "react";
import { ApiError, createClass, deleteClass, loadClasses, patchClass, type ClassPatch, type Project } from "./api";
import type { LabelClass } from "./canvas/types";
import { ClassRow } from "./classes/ClassRow";
import { DeleteDialog } from "./classes/DeleteDialog";
import { forgetProject } from "./imageStore";
import { Link } from "./route";
import { TypePill } from "./ProjectType";
import { HomeRail, ProjectTabs, Shell } from "./Shell";

const UNREACHABLE = "Cannot reach the server. Check that Gazerbeam is still running.";
const FAILED = "Could not save the change. Reload the page and try again.";
const taken = (name: string) => `A class named "${name}" already exists.`;

const moved = <T,>(list: T[], from: number, to: number): T[] => {
  const next = [...list];
  const [item] = next.splice(from, 1);
  if (item !== undefined) next.splice(to, 0, item);
  return next;
};

type Doomed = { cls: LabelClass; shapes: number; images: number; busy: boolean; error: string | null };
type Drag = { id: string; from: number; to: number };

function failureText(e: unknown, fallback: string): string {
  if (e instanceof ApiError && e.status >= 400 && e.status < 500) return fallback;
  return e instanceof ApiError ? FAILED : UNREACHABLE;
}

export function ClassesPage({ project }: { project: Project }) {
  const projectId = project.id;
  const [classes, setClasses] = useState<LabelClass[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [doomed, setDoomed] = useState<Doomed | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [name, setName] = useState("");
  const [addError, setAddError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const rows = useRef(new Map<string, HTMLTableRowElement>());
  const live = useRef<Drag | null>(null);

  const reload = useCallback(() => {
    loadClasses(projectId).then(
      (loaded) => { setClasses(loaded); setLoadFailed(false); },
      () => setLoadFailed(true),
    );
  }, [projectId]);

  useEffect(reload, [reload]);

  const setError = (id: string, message: string | null) =>
    setErrors((all) => {
      const { [id]: _gone, ...rest } = all;
      return message ? { ...rest, [id]: message } : rest;
    });

  const apply = (updated: LabelClass) => setClasses((all) => all && all.map((c) => (c.id === updated.id ? updated : c)));

  const change = async (cls: LabelClass, patch: ClassPatch, conflict: string): Promise<string | null> => {
    setError(cls.id, null);
    try {
      apply(await patchClass(projectId, cls.id, patch));
      return null;
    } catch (e) {
      const message = e instanceof ApiError && e.status === 409 ? conflict : failureText(e, FAILED);
      return message;
    }
  };

  const rename = async (cls: LabelClass, text: string): Promise<string | null> => {
    const next = text.trim();
    if (!next) return "Enter a name.";
    if (next === cls.name) return null;
    const failure = await change(cls, { name: next }, taken(next));
    return failure;
  };

  const quiet = async (cls: LabelClass, patch: ClassPatch, conflict: string) => {
    const failure = await change(cls, patch, conflict);
    if (failure) setError(cls.id, failure);
  };

  const place = async (cls: LabelClass, to: number) => {
    const from = classes?.findIndex((c) => c.id === cls.id) ?? -1;
    if (from < 0 || to < 0 || to === from || !classes || to >= classes.length) return;
    setClasses(moved(classes, from, to));
    setError(cls.id, null);
    try {
      await patchClass(projectId, cls.id, { position: to });
    } catch (e) {
      setError(cls.id, failureText(e, FAILED));
      reload();
    }
  };

  const grab = (cls: LabelClass, from: number) => (e: PointerEvent) => {
    if (e.button !== 0 || !classes) return;
    e.preventDefault();
    const start: Drag = { id: cls.id, from, to: from };
    live.current = start;
    setDrag(start);
    const move = (ev: globalThis.PointerEvent) => {
      const others = [...rows.current.entries()].filter(([id]) => id !== cls.id);
      const above = others.filter(([, el]) => {
        const r = el.getBoundingClientRect();
        return r.top + r.height / 2 < ev.clientY;
      }).length;
      if (live.current && live.current.to !== above) {
        live.current = { ...live.current, to: above };
        setDrag(live.current);
      }
    };
    const end = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
      const done = live.current;
      live.current = null;
      setDrag(null);
      if (done && done.to !== done.from) void place(cls, done.to);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
  };

  const remove = async (cls: LabelClass) => {
    setError(cls.id, null);
    try {
      await deleteClass(projectId, cls.id, false);
      setClasses((all) => all && all.filter((c) => c.id !== cls.id));
    } catch (e) {
      if (e instanceof ApiError && e.code === "class_in_use") {
        setDoomed({ cls, shapes: e.details?.shapes ?? cls.shapes, images: e.details?.images ?? 0, busy: false, error: null });
      } else setError(cls.id, failureText(e, FAILED));
    }
  };

  const confirm = async () => {
    if (!doomed) return;
    setDoomed({ ...doomed, busy: true, error: null });
    try {
      await deleteClass(projectId, doomed.cls.id, true);
      forgetProject(projectId);
      const gone = doomed.cls.id;
      setClasses((all) => all && all.filter((c) => c.id !== gone));
      setDoomed(null);
    } catch (e) {
      setDoomed({ ...doomed, busy: false, error: failureText(e, FAILED) });
    }
  };

  const add = async (e: FormEvent) => {
    e.preventDefault();
    const next = name.trim();
    if (!next) return setAddError("Enter a name.");
    setAdding(true);
    setAddError(null);
    try {
      const created = await createClass(projectId, next);
      setClasses((all) => [...(all ?? []), created]);
      setName("");
    } catch (err) {
      setAddError(err instanceof ApiError && err.code === "name_taken" ? taken(next) : failureText(err, FAILED));
    } finally {
      setAdding(false);
    }
  };

  const shown = classes && drag ? moved(classes, drag.from, drag.to) : classes;

  return (
    <Shell
      rail={<HomeRail />}
      crumb={<><Link to="/">Projects</Link><s>/</s><b title={project.name}>{project.name}</b><TypePill type={project.type} /></>}
      tabs={<ProjectTabs projectId={projectId} current="classes" />}
    >
      <main className="gridpage">
        <div className="page classes">
          <h1 className="vh">Classes of {project.name}</h1>
          <form className="addclass" onSubmit={add} noValidate>
            <input type="text" aria-label="New class name" aria-invalid={addError !== null} placeholder="New class name" autoComplete="off" value={name} onChange={(e) => { setName(e.target.value); setAddError(null); }} />
            <button type="submit" className="btn primary" disabled={adding}>Add class</button>
          </form>
          {addError && <p className="err" role="alert">{addError}</p>}
          {loadFailed && (
            <p className="empty error" role="alert">
              {UNREACHABLE} <button type="button" className="btn" onClick={reload}>Retry</button>
            </p>
          )}
          {shown && shown.length === 0 && <p className="empty">No classes yet.</p>}
          {shown && shown.length > 0 && (
            <table className="ctable">
              <thead>
                <tr><th className="grab"><span className="vh">Reorder</span></th><th><span className="vh">Color</span></th><th scope="col">Name</th><th scope="col">Hotkey</th><th scope="col">Labels</th><th><span className="vh">Actions</span></th></tr>
              </thead>
              <tbody>
                {shown.map((c, i) => (
                  <ClassRow
                    key={c.id}
                    cls={c}
                    all={shown}
                    index={i}
                    error={errors[c.id] ?? null}
                    dragging={drag?.id === c.id}
                    rowRef={(el) => { if (el) rows.current.set(c.id, el); else rows.current.delete(c.id); }}
                    onRename={(text) => rename(c, text)}
                    onColor={(color) => void quiet(c, { color }, FAILED)}
                    onKey={(key) => void quiet(c, { key }, "That key is used by another class.")}
                    onMove={(d) => void place(c, i + d)}
                    onDelete={() => void remove(c)}
                    onGrab={grab(c, i)}
                  />
                ))}
              </tbody>
            </table>
          )}
        </div>
      </main>
      {doomed && (
        <DeleteDialog name={doomed.cls.name} shapes={doomed.shapes} images={doomed.images} busy={doomed.busy} error={doomed.error} onCancel={() => setDoomed(null)} onConfirm={() => void confirm()} />
      )}
    </Shell>
  );
}
