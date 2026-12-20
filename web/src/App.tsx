import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Canvas } from "./canvas/Canvas";
import type { Choice } from "./canvas/ClassPicker";
import type { Box, LabelClass, Pending, Rectangle, Tool } from "./canvas/types";
import { Link, navigate, replace } from "./route";
import { gridUrl, imageUrl, rememberLast, returnUrl, STATUS_LABEL, STATUSES, statusOf } from "./gridMemory";
import { loadMore, patchShapes, patchStatus, useImageList } from "./imageStore";
import { SoonNote, TypePill } from "./ProjectType";
import { HomeRail, Shell } from "./Shell";
import { ApiError, createClass, fileUrl, loadBoxes, loadClasses, saveBoxes, setStatus, type OtherShape, type Project, type Status } from "./api";

const TOOLS: Record<Project["type"], Tool[]> = {
  detection: ["select", "box"],
  segmentation: ["select"],
  classification: ["select"],
};

type Loaded = { src: string; img: HTMLImageElement | null };

function useImage(src: string) {
  const [state, setState] = useState<Loaded | null>(null);
  useEffect(() => {
    const i = new Image();
    i.onload = () => setState({ src, img: i });
    i.onerror = () => setState({ src, img: null });
    i.src = src;
  }, [src]);
  const current = state?.src === src ? state : null;
  return { image: current?.img ?? null, failed: current !== null && current.img === null };
}

const filterOf = (projectId: string) => statusOf(new URL(returnUrl(projectId), location.origin).search);

type Props = { project: Project; imageId: string; panel: ReactNode };

export function ProjectView({ project, imageId, panel }: Props) {
  const projectId = project.id;
  const [classes, setClasses] = useState<LabelClass[]>([]);
  const [unreachable, setUnreachable] = useState(false);
  const [boxes, setLocalBoxes] = useState<Box[]>([]);
  const [tool, setTool] = useState<Tool>(() => TOOLS[project.type][1] ?? "select");
  const [activeClass, setActiveClass] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [saveFailed, setSaveFailed] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const [picking, setPicking] = useState(false);
  const [classError, setClassError] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [filter, setFilter] = useState<Status | null>(() => filterOf(projectId));
  const versions = useRef(new Map<string, number>());
  const others = useRef(new Map<string, OtherShape[]>());
  const queue = useRef<Promise<void>>(Promise.resolve());
  const currentId = useRef<string | undefined>(undefined);

  const boxesRef = useRef(boxes);
  boxesRef.current = boxes;
  const classesRef = useRef(classes);
  classesRef.current = classes;
  const pendingRef = useRef(pending);
  pendingRef.current = pending;

  const noClasses = classes.length === 0;
  const allowed = TOOLS[project.type];
  const active: Tool = allowed.includes(tool) ? tool : "select";

  const list = useImageList(projectId, filter);
  const index = list.items.findIndex((i) => i.id === imageId);
  const item = list.items[index];
  const absent = index < 0 && list.done && filter === null;
  currentId.current = item?.id;
  const { image, failed: fileMissing } = useImage(item ? fileUrl(item.id) : "");

  const counts = project.image_counts;
  const total = filter ? counts[filter] : STATUSES.reduce((n, s) => n + counts[s], 0);
  const last = list.items.length - 1;

  useEffect(() => {
    loadClasses(projectId).then(
      (loaded) => {
        setClasses(loaded);
        setActiveClass(loaded[0]?.id ?? "");
      },
      () => setUnreachable(true),
    );
  }, [projectId]);

  useEffect(() => {
    if (list.failed) return;
    const behind = index < 0 ? !list.done : index >= last - 2 && !list.done;
    if (behind) void loadMore(projectId, filter, 1000);
    else if (index < 0 && list.done && filter !== null) setFilter(null);
  }, [projectId, filter, index, last, list.done, list.failed, list.items.length]);

  useEffect(() => {
    if (item) rememberLast(projectId, item.id);
  }, [projectId, item?.id]);

  const applyServer = async (id: string) => {
    const server = await loadBoxes(id);
    versions.current.set(id, server.version);
    others.current.set(id, server.others);
    if (currentId.current === id) setLocalBoxes(server.boxes);
  };

  useEffect(() => {
    if (!item) return;
    setLocalBoxes([]);
    setSelectedId(null);
    setPending(null);
    applyServer(item.id).catch(() => setUnreachable(true));
  }, [item?.id]);

  const setBoxes = (next: Box[]) => {
    if (!item) return;
    const id = item.id;
    setLocalBoxes(next);
    queue.current = queue.current.then(async () => {
      try {
        const saved = await saveBoxes(id, versions.current.get(id) ?? 0, next, others.current.get(id) ?? []);
        versions.current.set(id, saved.version);
        patchShapes(projectId, id, saved.shapes);
        setSaveFailed(false);
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) {
          await applyServer(id);
          const fresh = await loadClasses(projectId).catch(() => null);
          if (fresh) setClasses(fresh);
        }
        else setSaveFailed(true);
      }
    });
  };

  const ensureClass = async (name: string): Promise<LabelClass> => {
    const known = classesRef.current.find((c) => c.name.toLowerCase() === name.toLowerCase());
    if (known) return known;
    try {
      const created = await createClass(projectId, name);
      setClasses((all) => [...all, created]);
      return created;
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "name_taken")) throw e;
      const fresh = await loadClasses(projectId);
      setClasses(fresh);
      const found = fresh.find((c) => c.name.toLowerCase() === name.toLowerCase());
      if (!found) throw e;
      return found;
    }
  };

  const onDraw = (rect: Rectangle) => {
    setSelectedId(null);
    setPending({ id: "b" + Math.random().toString(36).slice(2, 9), ...rect });
  };

  const onChoose = async (targetId: string, choice: Choice) => {
    setPicking(true);
    setClassError(null);
    try {
      const cls = choice.kind === "existing" ? choice.id : (await ensureClass(choice.name)).id;
      const draw = pendingRef.current;
      if (draw && draw.id === targetId) {
        setPending(null);
        setBoxes([...boxesRef.current, { id: draw.id, cls, x: draw.x, y: draw.y, w: draw.w, h: draw.h }]);
      } else if (boxesRef.current.some((b) => b.id === targetId && b.cls !== cls)) {
        setBoxes(boxesRef.current.map((b) => (b.id === targetId ? { ...b, cls } : b)));
      }
      setActiveClass(cls);
      setSelectedId(null);
    } catch {
      setClassError("Could not save the class. Check that Aquarela is still running and try again.");
    } finally {
      setPicking(false);
    }
  };

  const onCancelPick = () => {
    setClassError(null);
    if (pendingRef.current) setPending(null);
    else setSelectedId(null);
  };

  const addFirstClass = async (e: FormEvent) => {
    e.preventDefault();
    const name = newName.trim();
    if (!name || picking) return;
    setPicking(true);
    setClassError(null);
    try {
      const created = await ensureClass(name);
      setActiveClass(created.id);
      setNewName("");
    } catch {
      setClassError("Could not save the class. Check that Aquarela is still running and try again.");
    } finally {
      setPicking(false);
    }
  };

  const changeStatus = (status: Status) => {
    if (!item) return;
    patchStatus(projectId, item.id, status);
    setStatus(item.id, status);
  };

  const go = (d: number) => {
    const next = list.items[index + d];
    if (next) replace(imageUrl(projectId, next.id));
  };

  // Keyboard shortcuts
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.activeElement instanceof HTMLInputElement) return;
      const k = e.key.toLowerCase();
      if (k === "v") setTool("select");
      if (k === "b" && allowed.includes("box")) setTool("box");
      const cls = classes.find((c) => c.key === e.key);
      if (cls) {
        setActiveClass(cls.id);
        if (selectedId && !pendingRef.current) setBoxes(boxes.map((b) => (b.id === selectedId ? { ...b, cls: cls.id } : b)));
      }
      if ((e.key === "Delete" || e.key === "Backspace") && selectedId) {
        setBoxes(boxes.filter((b) => b.id !== selectedId));
        setSelectedId(null);
      }
      if (e.key === "Escape") {
        if (selectedId) setSelectedId(null);
        else navigate(returnUrl(projectId));
      }
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "ArrowRight") go(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const perClass = useMemo(() => Object.fromEntries(classes.map((c) => [c.id, boxes.filter((b) => b.cls === c.id).length])), [classes, boxes]);

  const back = returnUrl(projectId);
  if (unreachable) {
    return (
      <Shell rail={<HomeRail />}>
        <div className="notice">
          <Link to="/">Projects</Link>
          <p className="empty">Cannot reach the server. Check that Aquarela is running and reload.</p>
        </div>
      </Shell>
    );
  }
  if (absent) {
    return (
      <Shell rail={<HomeRail />}>
        <div className="notice">
          <h2>This image is not in this project.</h2>
          <Link to={gridUrl(projectId, null)}>Back to {project.name}</Link>
        </div>
      </Shell>
    );
  }

  const pager = (
    <div className="pager">
      <button onClick={() => go(-1)} disabled={index <= 0} aria-label="Previous image">‹</button>
      <span>{index >= 0 ? index + 1 : "–"} / {Math.max(total, list.done ? list.items.length : 0)}</span>
      <button onClick={() => go(1)} disabled={index < 0 || index >= last} aria-label="Next image">›</button>
    </div>
  );

  return (
    <Shell
      panel
      crumb={<><Link to="/">Projects</Link><s>/</s><Link to={back} className="here" title={project.name}>{project.name}</Link><TypePill type={project.type} /></>}
      action={<div className="actions"><button className="btn primary">Export</button></div>}
      rail={
        <>
          <button className={`tool ${active === "select" ? "on" : ""}`} onClick={() => setTool("select")} title="Select (V)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M5 3l14 8-6 2-2 6z" /></svg>
            <kbd>V</kbd>
          </button>
          {allowed.includes("box") && (
            <button className={`tool ${active === "box" ? "on" : ""}`} onClick={() => setTool("box")} title="Box (B)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="4" y="5" width="16" height="14" rx="1" /></svg>
              <kbd>B</kbd>
            </button>
          )}
        </>
      }
    >
      <main>
        <SoonNote type={project.type} />
        {fileMissing && (
          <div className="emptywrap">
            <div className="blank">
              <p>This image's file is missing from the project folder.</p>
              <Link to={back}>Back to {project.name}</Link>
              {pager}
            </div>
          </div>
        )}
        {image && (
          <Canvas
            image={image}
            boxes={boxes}
            classes={classes}
            activeClass={activeClass}
            tool={active}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onChange={setBoxes}
            pending={pending}
            picking={picking}
            onDraw={onDraw}
            onChoose={onChoose}
            onCancelPick={onCancelPick}
            below={pager}
          />
        )}
        {panel}
      </main>

      <aside>
        <section>
          <Link to="/" className="back"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M15 6l-6 6 6 6" /></svg>Projects</Link>
          <div className="field"><span>Project</span><b>{project.name}</b></div>
        </section>
        {item && (
          <section>
            <h3>Image</h3>
            <div className="field"><span>Name</span><b>{item.name}</b></div>
            <label className="field">
              <span>Status</span>
              <select aria-label="Status" value={item.status} onChange={(e) => changeStatus(e.target.value as Status)}>
                {Object.entries(STATUS_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
          </section>
        )}
        <section>
          <h3>Classes</h3>
          {noClasses && (
            <>
              <p className="empty">No classes yet.</p>
              <form className="newclass" onSubmit={addFirstClass}>
                <input type="text" aria-label="New class name" placeholder="New class name" autoComplete="off" value={newName} disabled={picking} onChange={(e) => setNewName(e.target.value)} />
              </form>
            </>
          )}
          {classes.map((c) => (
            <div key={c.id} className={`row ${c.id === activeClass ? "on" : ""}`} onClick={() => setActiveClass(c.id)}>
              <span className="dot" style={{ background: c.color }} />
              {c.name}
              <span className="n">{perClass[c.id]}</span>
              {c.key && <kbd>{c.key}</kbd>}
            </div>
          ))}
          {classError && <p className="empty error" role="alert">{classError}</p>}
          <Link to={`/projects/${projectId}/classes`} className="manage">Manage classes</Link>
        </section>
        <section>
          <h3>Labels <span>{boxes.length}</span></h3>
          {saveFailed && <p className="empty error" role="alert">Could not save the labels. Reload the page to see what was saved.</p>}
          {boxes.length === 0 && project.type === "detection" && <p className="empty">Press B and drag on the image to draw a box.</p>}
          {boxes.map((b) => (
            <div key={b.id} className={`row ${b.id === selectedId ? "on" : ""}`} onClick={() => { setTool("select"); setSelectedId(b.id); }}>
              <span className="dot" style={{ background: classes.find((c) => c.id === b.cls)?.color }} />
              {classes.find((c) => c.id === b.cls)?.name}
              <span className="n">{Math.round(b.w)}×{Math.round(b.h)}</span>
            </div>
          ))}
        </section>
      </aside>
    </Shell>
  );
}
