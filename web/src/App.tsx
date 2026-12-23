import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Canvas } from "./canvas/Canvas";
import type { Choice } from "./canvas/ClassPicker";
import { BoxNote } from "./canvas/BoxNote";
import { MAX_POINTS, MIN_POINTS, removeAt } from "./canvas/polygon";
import type { Box, LabelClass, Pending, Point, Polygon, Rectangle, Tool } from "./canvas/types";
import { Link, navigate, replace } from "./route";
import { gridUrl, imageUrl, rememberLast, returnUrl, STATUS_LABEL, STATUSES, statusOf } from "./gridMemory";
import { loadMore, patchShapes, patchStatus, useImageList } from "./imageStore";
import { SoonNote, TypePill } from "./ProjectType";
import { HomeRail, Shell } from "./Shell";
import { ApiError, createClass, fileUrl, loadClasses, loadShapes, saveShapes, setStatus, type OtherShape, type Project, type Status } from "./api";

const TOOLS: Record<Project["type"], Tool[]> = {
  detection: ["select", "box"],
  segmentation: ["select", "polygon"],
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
  const [polygons, setLocalPolygons] = useState<Polygon[]>([]);
  const [vertex, setVertex] = useState<number | null>(null);
  const [draft, setDraft] = useState<Point[]>([]);
  const [activeClass, setActiveClass] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [saveFailed, setSaveFailed] = useState<"offline" | "rejected" | null>(null);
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
  const polygonsRef = useRef(polygons);
  polygonsRef.current = polygons;
  const classesRef = useRef(classes);
  classesRef.current = classes;
  const pendingRef = useRef(pending);
  pendingRef.current = pending;

  const noClasses = classes.length === 0;
  const legacy = project.type === "segmentation";
  const blocked = legacy && boxes.length > 0;
  const allowed = TOOLS[project.type];
  const active: Tool = !allowed.includes(tool) || (blocked && tool === "polygon") ? "select" : tool;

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
    const server = await loadShapes(id);
    versions.current.set(id, server.version);
    others.current.set(id, server.others);
    if (currentId.current === id) {
      setLocalBoxes(server.boxes);
      setLocalPolygons(server.polygons);
    }
  };

  useEffect(() => {
    if (!item) return;
    setLocalBoxes([]);
    setLocalPolygons([]);
    setSelectedId(null);
    setVertex(null);
    setDraft([]);
    setPending(null);
    setSaveFailed(null);
    applyServer(item.id).catch(() => setUnreachable(true));
  }, [item?.id]);

  const commit = (nextBoxes: Box[], nextPolygons: Polygon[]) => {
    if (!item) return;
    const id = item.id;
    setLocalBoxes(nextBoxes);
    setLocalPolygons(nextPolygons);
    setVertex(null);
    queue.current = queue.current.then(async () => {
      try {
        const saved = await saveShapes(id, versions.current.get(id) ?? 0, nextBoxes, nextPolygons, others.current.get(id) ?? []);
        versions.current.set(id, saved.version);
        patchShapes(projectId, id, saved.shapes);
        setSaveFailed(null);
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) {
          await applyServer(id);
          const fresh = await loadClasses(projectId).catch(() => null);
          if (fresh) setClasses(fresh);
        } else setSaveFailed(e instanceof ApiError ? "rejected" : "offline");
      }
    });
  };
  const setBoxes = (next: Box[]) => commit(next, polygonsRef.current);
  const setPolygons = (next: Polygon[]) => commit(boxesRef.current, next);
  const recolor = (id: string, cls: string) => {
    commit(boxesRef.current.map((b) => (b.id === id ? { ...b, cls } : b)), polygonsRef.current.map((q) => (q.id === id ? { ...q, cls } : q)));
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
    setPending({ id: "b" + Math.random().toString(36).slice(2, 9), kind: "box", ...rect });
  };

  const onClosePolygon = (points: Point[]) => {
    if (points.length < MIN_POINTS || points.length > MAX_POINTS) return;
    setSelectedId(null);
    setDraft([]);
    setPending({ id: "p" + Math.random().toString(36).slice(2, 9), kind: "polygon", points });
  };

  const onChoose = async (targetId: string, choice: Choice) => {
    setPicking(true);
    setClassError(null);
    try {
      const cls = choice.kind === "existing" ? choice.id : (await ensureClass(choice.name)).id;
      const draw = pendingRef.current;
      if (draw && draw.id === targetId) {
        setPending(null);
        if (draw.kind === "box") setBoxes([...boxesRef.current, { id: draw.id, cls, x: draw.x, y: draw.y, w: draw.w, h: draw.h }]);
        else setPolygons([...polygonsRef.current, { id: draw.id, cls, points: draw.points }]);
      } else if ([...boxesRef.current, ...polygonsRef.current].some((b) => b.id === targetId && b.cls !== cls)) {
        recolor(targetId, cls);
      }
      setActiveClass(cls);
      setSelectedId(null);
    } catch {
      setClassError("Could not save the class. Check that Telescope is still running and try again.");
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
      setClassError("Could not save the class. Check that Telescope is still running and try again.");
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
      if (draft.length > 0 && !pendingRef.current) {
        if (e.key === "Enter" && draft.length >= MIN_POINTS) onClosePolygon(draft);
        else if (e.key === "Backspace") setDraft(draft.slice(0, -1));
        else if (e.key === "Escape") setDraft([]);
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      }
      if (k === "v") setTool("select");
      if (k === "b" && allowed.includes("box")) setTool("box");
      if (k === "p" && allowed.includes("polygon")) setTool("polygon");
      const cls = classes.find((c) => c.key === e.key);
      if (cls) {
        setActiveClass(cls.id);
        if (selectedId && !pendingRef.current) recolor(selectedId, cls.id);
      }
      if ((e.key === "Delete" || e.key === "Backspace") && selectedId) {
        const poly = polygons.find((q) => q.id === selectedId);
        if (poly && vertex !== null) {
          if (poly.points.length > MIN_POINTS) setPolygons(polygons.map((q) => (q.id === poly.id ? { ...q, points: removeAt(q.points, vertex) } : q)));
        } else {
          commit(boxes.filter((b) => b.id !== selectedId), polygons.filter((q) => q.id !== selectedId));
          setSelectedId(null);
        }
      }
      if (e.key === "Escape") {
        if (selectedId) {
          setSelectedId(null);
          setVertex(null);
        } else navigate(returnUrl(projectId));
      }
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "ArrowRight") go(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const perClass = useMemo(() => Object.fromEntries(classes.map((c) => [c.id, boxes.filter((b) => b.cls === c.id).length + polygons.filter((q) => q.cls === c.id).length])), [classes, boxes, polygons]);

  const back = returnUrl(projectId);
  if (unreachable) {
    return (
      <Shell rail={<HomeRail />}>
        <div className="notice">
          <Link to="/">Projects</Link>
          <p className="empty">Cannot reach the server. Check that Telescope is running and reload.</p>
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
          {allowed.includes("polygon") && (
            <button className={`tool ${active === "polygon" ? "on" : ""}`} onClick={() => !blocked && setTool("polygon")} aria-disabled={blocked} title={blocked ? "Delete the boxes to draw polygons" : "Polygon (P)"}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"><path d="M5 9l7-5 7 6-3 9H8z" /></svg>
              <kbd>P</kbd>
            </button>
          )}
        </>
      }
    >
      <main>
        <SoonNote type={project.type} />
        {legacy && blocked && image && <BoxNote count={boxes.length} onDelete={() => setBoxes([])} />}
        {saveFailed === "offline" && <p className="soon error" role="alert">Cannot reach the server. Check that Telescope is still running.</p>}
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
            polygons={polygons}
            legacy={legacy}
            classes={classes}
            activeClass={activeClass}
            tool={active}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onChange={setBoxes}
            onChangePolygons={setPolygons}
            vertex={vertex}
            onVertex={setVertex}
            draft={draft}
            onDraft={setDraft}
            onClosePolygon={onClosePolygon}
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
          <h3>Labels <span>{boxes.length + polygons.length}</span></h3>
          {saveFailed === "rejected" && <p className="empty error" role="alert">Could not save the labels. Reload the page to see what was saved.</p>}
          {boxes.length + polygons.length === 0 && project.type === "detection" && <p className="empty">Press B and drag on the image to draw a box.</p>}
          {boxes.length + polygons.length === 0 && project.type === "segmentation" && <p className="empty">Press P and click on the image to outline a polygon.</p>}
          {boxes.map((b) => (
            <div key={b.id} className={`row ${b.id === selectedId ? "on" : ""}`} onClick={() => { setTool("select"); setSelectedId(b.id); }}>
              <span className="dot" style={{ background: classes.find((c) => c.id === b.cls)?.color }} />
              {classes.find((c) => c.id === b.cls)?.name}
              <span className="n">{Math.round(b.w)}×{Math.round(b.h)}</span>
            </div>
          ))}
          {polygons.map((q) => (
            <div key={q.id} className={`row ${q.id === selectedId ? "on" : ""}`} onClick={() => { setTool("select"); setSelectedId(q.id); }}>
              <span className="dot" style={{ background: classes.find((c) => c.id === q.cls)?.color }} />
              {classes.find((c) => c.id === q.cls)?.name}
              <span className="n">{q.points.length} pts</span>
            </div>
          ))}
        </section>
      </aside>
    </Shell>
  );
}
