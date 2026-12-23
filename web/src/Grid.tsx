import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { loadClasses, type GridImage, type Project, type Status } from "./api";
import { gridUrl, imageUrl, lastViewed, rememberLast, rememberReturn, rememberTop, savedTop, STATUSES, STATUS_LABEL, statusOf } from "./gridMemory";
import { loadMore, retry, useImageList } from "./imageStore";
import { TypePill } from "./ProjectType";
import { HomeRail, ProjectTabs, Shell } from "./Shell";
import { Link, replace, useRoute } from "./route";
import { Thumb } from "./Thumb";
import { ACCEPT, collectDropped, hasFiles } from "./upload/files";

const MIN_TILE = 160;
const GAP = 8;
const PAGE = 100;
const OVERSCAN = 2;

const num = (n: number) => n.toLocaleString("en-US");

function PlusIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

function ImageIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <circle cx="9" cy="10" r="1.6" />
      <path d="M4 18l5-5 4 4 3-3 4 4" />
    </svg>
  );
}

function useDroppedFiles(onFiles: (files: File[]) => void) {
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    let depth = 0;
    const enter = (e: DragEvent) => {
      if (!hasFiles(e.dataTransfer)) return;
      e.preventDefault();
      depth += 1;
      setDragging(true);
    };
    const over = (e: DragEvent) => {
      if (!hasFiles(e.dataTransfer) || !e.dataTransfer) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
      setDragging(true);
    };
    const leave = (e: DragEvent) => {
      if (!hasFiles(e.dataTransfer)) return;
      depth = Math.max(0, depth - 1);
      if (depth === 0) setDragging(false);
    };
    const reset = () => {
      depth = 0;
      setDragging(false);
    };
    const drop = (e: DragEvent) => {
      if (!hasFiles(e.dataTransfer) || !e.dataTransfer) return;
      e.preventDefault();
      depth = 0;
      setDragging(false);
      void collectDropped(e.dataTransfer).then(onFiles);
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    window.addEventListener("dragend", reset);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
      window.removeEventListener("dragend", reset);
    };
  }, [onFiles]);
  return dragging;
}

type BodyProps = { projectId: string; status: Status | null; total: number; colors: Map<string, string> | null; onClear: () => void };

function GridBody({ projectId, status, total, colors, onClear }: BodyProps) {
  const list = useImageList(projectId, status);
  const scroller = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const top = useRef(0);
  const restored = useRef(false);
  const [width, setWidth] = useState(0);
  const [height, setHeight] = useState(0);
  const [scrollTop, setScrollTop] = useState(0);
  const [flash, setFlash] = useState<string | null>(null);

  useLayoutEffect(() => {
    const box = scroller.current;
    const content = inner.current;
    if (!box || !content) return;
    const ro = new ResizeObserver(() => {
      setWidth(content.clientWidth);
      setHeight(box.clientHeight);
    });
    ro.observe(box);
    ro.observe(content);
    return () => ro.disconnect();
  }, []);

  const cols = Math.max(1, Math.floor((width + GAP) / (MIN_TILE + GAP)));
  const size = Math.max(1, (width - GAP * (cols - 1)) / cols);
  const rowH = size + GAP;
  const count = Math.max(total, list.items.length);
  const rows = Math.ceil(count / cols);

  const first = Math.max(0, Math.floor(scrollTop / rowH) - OVERSCAN);
  const last = Math.min(rows - 1, Math.ceil((scrollTop + height) / rowH) + OVERSCAN);
  const needed = Math.min(count, (last + 1) * cols + cols * Math.max(1, Math.ceil(height / rowH)));

  useEffect(() => {
    if (width === 0 || list.failed || list.done || list.items.length >= needed) return;
    void loadMore(projectId, status, PAGE);
  }, [projectId, status, width, list.failed, list.done, list.items.length, needed]);

  useLayoutEffect(() => {
    const box = scroller.current;
    if (!box || restored.current || width === 0 || height === 0) return;
    restored.current = true;
    let target = savedTop(projectId, status);
    const id = lastViewed(projectId);
    const at = id ? list.items.findIndex((i) => i.id === id) : -1;
    if (at >= 0) {
      const rowTop = Math.floor(at / cols) * rowH;
      if (rowTop < target || rowTop + size > target + height) target = Math.max(0, rowTop - (height - size) / 2);
      setFlash(id);
    }
    box.scrollTop = target;
    top.current = box.scrollTop;
    setScrollTop(box.scrollTop);
  }, [projectId, status, width, height, cols, rowH, size, list.items]);

  useEffect(() => {
    if (!flash) return;
    const timer = window.setTimeout(() => setFlash(null), 2500);
    return () => window.clearTimeout(timer);
  }, [flash]);

  useEffect(() => () => rememberTop(projectId, status, top.current), [projectId, status]);

  const frame = useRef(0);
  const onScroll = () => {
    const box = scroller.current;
    if (!box) return;
    top.current = box.scrollTop;
    if (frame.current) return;
    frame.current = requestAnimationFrame(() => {
      frame.current = 0;
      setScrollTop(top.current);
    });
  };

  const onOpen = useCallback(
    (image: GridImage) => {
      rememberReturn(projectId, location.pathname + location.search);
      rememberLast(projectId, image.id);
      rememberTop(projectId, status, top.current);
    },
    [projectId, status],
  );

  const firstGap = list.items.length;
  const gapRow = Math.floor(firstGap / cols);
  const showError = list.failed && list.items.length < count;
  const errorTop = Math.max(scrollTop + 8, (firstGap % cols === 0 ? gapRow : gapRow + 1) * rowH);

  const rendered: ReactNode[] = [];
  if (width > 0) {
    for (let r = first; r <= last; r += 1) {
      const tiles: ReactNode[] = [];
      for (let c = 0; c < cols; c += 1) {
        const i = r * cols + c;
        if (i >= count) break;
        const image = list.items[i];
        tiles.push(
          image ? (
            <Thumb key={image.id} image={image} href={imageUrl(projectId, image.id)} size={size} colors={colors} flash={flash === image.id} onOpen={onOpen} />
          ) : (
            <span key={`p${i}`} className="tile ghost" aria-hidden="true" />
          ),
        );
      }
      rendered.push(
        <div key={r} className="row8" style={{ top: r * rowH, height: size, gridTemplateColumns: `repeat(${cols}, 1fr)` }}>
          {tiles}
        </div>,
      );
    }
  }

  const empty = (list.done || total === 0) && list.items.length === 0 && status !== null;

  return (
    <div className="gridscroll" ref={scroller} onScroll={onScroll} role="region" aria-label="Images">
      <div className="gridinner" ref={inner} style={{ height: rows * rowH - (rows > 0 ? GAP : 0) }}>
        {rendered}
        {showError && (
          <div className="rowerr" role="alert" style={{ top: errorTop }}>
            <span>Cannot reach the server. Check that Telescope is still running.</span>
            <button type="button" className="btn" onClick={() => void retry(projectId, status, PAGE)}>Retry</button>
          </div>
        )}
      </div>
      {empty && (
        <div className="emptywrap short">
          <div className="blank">
            <p>No images in {STATUS_LABEL[status]}.</p>
            <button type="button" className="btn" onClick={onClear}>Show all</button>
          </div>
        </div>
      )}
    </div>
  );
}

type Props = {
  project: Project;
  refresh: () => void;
  onFiles: (files: File[]) => void;
  panel: ReactNode;
};

export function Grid({ project, refresh, onFiles, panel }: Props) {
  const { search } = useRoute();
  const status = statusOf(search);
  const picker = useRef<HTMLInputElement>(null);
  const [colors, setColors] = useState<Map<string, string> | null>(null);
  const dragging = useDroppedFiles(onFiles);
  const counts = project.image_counts;
  const all = STATUSES.reduce((n, s) => n + counts[s], 0);

  useEffect(() => {
    refresh();
    loadClasses(project.id).then(
      (classes) => setColors(new Map(classes.map((c) => [c.id, c.color]))),
      () => setColors(new Map()),
    );
  }, [project.id, refresh]);

  const choose = () => picker.current?.click();
  const filterTo = (next: Status | null) => {
    rememberTop(project.id, next, 0);
    rememberLast(project.id, "");
    replace(gridUrl(project.id, next));
  };
  const total = useMemo(() => (status ? counts[status] : all), [status, counts, all]);

  const tabs: [Status | null, string, number][] = [[null, "All", all], ...STATUSES.map((s): [Status, string, number] => [s, STATUS_LABEL[s], counts[s]])];

  return (
    <Shell
      rail={<HomeRail />}
      crumb={<><Link to="/">Projects</Link><s>/</s><b title={project.name}>{project.name}</b><TypePill type={project.type} /></>}
      tabs={<ProjectTabs projectId={project.id} current="images" />}
      action={
        <div className="actions">
          <button type="button" className="btn primary newbtn" onClick={choose}>
            <PlusIcon />
            Add images
          </button>
        </div>
      }
    >
      <main className="gridpage">
        <h1 className="vh">{project.name}</h1>
        {all === 0 ? (
          <div className="emptywrap">
            <button type="button" className={`dropzone${dragging ? " over" : ""}`} onClick={choose}>
              <span className="ic"><ImageIcon /></span>
              <span className="lead">Drop images or a folder here, or click to add them</span>
              <span className="faint">JPEG, PNG, WebP or BMP</span>
            </button>
          </div>
        ) : (
          <>
            <div className="filters" role="group" aria-label="Filter by status">
              {tabs.map(([value, label, n]) => (
                <button key={label} type="button" className={`seg${value === status ? " on" : ""}`} aria-pressed={value === status} onClick={() => filterTo(value)}>
                  {value && <i className={`sdot inline ${value}`} aria-hidden="true" />}
                  {label}
                  <span className="n">{num(n)}</span>
                </button>
              ))}
            </div>
            <GridBody key={status ?? "all"} projectId={project.id} status={status} total={total} colors={colors} onClear={() => filterTo(null)} />
          </>
        )}
        {panel}
      </main>
      <input
        ref={picker}
        type="file"
        multiple
        accept={ACCEPT}
        className="vh"
        tabIndex={-1}
        aria-label="Choose images"
        onChange={(e) => {
          onFiles(Array.from(e.target.files ?? []));
          e.target.value = "";
        }}
      />
      {dragging && all > 0 && (
        <div className="dropveil" aria-hidden="true">
          <p>Drop images to add them to {project.name}</p>
        </div>
      )}
    </Shell>
  );
}
