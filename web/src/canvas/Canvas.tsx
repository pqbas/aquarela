import { useEffect, useRef, useState, type ReactNode } from "react";
import type Konva from "konva";
import { Circle, Group, Image as KImage, Layer, Line, Rect, Stage, Transformer } from "react-konva";
import { fit, zoomAt } from "./camera";
import { ClassPicker, type Choice } from "./ClassPicker";
import { bounds, CLOSE_RADIUS, distance, flat, insertAt, MAX_POINTS, midpoint, replaceAt, topmost, touchesNeighbour } from "./polygon";
import type { Box, Camera, LabelClass, Pending, Point, Polygon, Rectangle, Tool } from "./types";

type Props = {
  image: HTMLImageElement;
  boxes: Box[];
  polygons: Polygon[];
  /** Boxes in a project that no longer accepts them: shown dashed, deletable, never edited. */
  legacy: boolean;
  classes: LabelClass[];
  activeClass: string;
  tool: Tool;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onChange: (boxes: Box[]) => void;
  onChangePolygons: (polygons: Polygon[]) => void;
  vertex: number | null;
  onVertex: (index: number | null) => void;
  draft: Point[];
  onDraft: (points: Point[]) => void;
  onClosePolygon: (points: Point[]) => void;
  pending: Pending | null;
  picking: boolean;
  onDraw: (rect: Rectangle) => void;
  onChoose: (target: string, choice: Choice) => void;
  onCancelPick: () => void;
  /** Rendered centered at the bottom edge of the canvas, fixed on screen. */
  below?: ReactNode;
};

type Pan = { sx: number; sy: number; cam: Camera };
type Rubber = { x0: number; y0: number; x1: number; y1: number };
type VertexDrag = { id: string; index: number; inserted: boolean; moved: boolean; sx: number; sy: number };
type Live = { id: string; points: Point[] };

const HANDLE = /^([vm])h(\d+)$/;
const SHAPES = ["box", "poly", "legacy"];

const isTyping = () => document.activeElement instanceof HTMLInputElement;

/**
 * The labeling canvas. One camera (pan and zoom) moves a single group that
 * holds the image at (0, 0), so every box lives in image pixels.
 */
export function Canvas({ image, boxes, polygons, legacy, classes, activeClass, tool, selectedId, onSelect, onChange, onChangePolygons, vertex, onVertex, draft, onDraft, onClosePolygon, pending, picking, onDraw, onChoose, onCancelPick, below }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const groupRef = useRef<Konva.Group>(null);
  const trRef = useRef<Konva.Transformer>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [cam, setCam] = useState<Camera>({ x: 0, y: 0, z: 1 });
  const [pan, setPan] = useState<Pan | null>(null);
  const [rubber, setRubberState] = useState<Rubber | null>(null);
  const rubberRef = useRef<Rubber | null>(null);
  const setRubber = (r: Rubber | null) => { rubberRef.current = r; setRubberState(r); };
  const [space, setSpace] = useState(false);
  const [cursorAt, setCursorAt] = useState<Point | null>(null);
  const [live, setLiveState] = useState<Live | null>(null);
  const dragRef = useRef<VertexDrag | null>(null);
  const liveRef = useRef<Live | null>(null);
  const setDrag = (d: VertexDrag | null) => { dragRef.current = d; };
  const setLive = (l: Live | null) => { liveRef.current = l; setLiveState(l); };

  const iw = image.naturalWidth;
  const ih = image.naturalHeight;
  const color = (cls: string) => classes.find((c) => c.id === cls)?.color ?? "#fff";

  // Track the viewport size
  useEffect(() => {
    const el = wrapRef.current!;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Fit when the image changes or the viewport is first measured
  const fitted = useRef<HTMLImageElement | null>(null);
  useEffect(() => {
    if (!size.w || fitted.current === image) return;
    fitted.current = image;
    setCam(fit(size.w, size.h, iw, ih));
  }, [image, size, iw, ih]);

  // Keyboard: Space to pan, F to fit
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (isTyping()) return;
      if (e.code === "Space") { setSpace(true); e.preventDefault(); }
      if (e.key === "f") setCam(fit(size.w, size.h, iw, ih));
    };
    const up = (e: KeyboardEvent) => { if (e.code === "Space") setSpace(false); };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); };
  }, [size, iw, ih]);

  // Attach the resize handles to the selected box
  useEffect(() => {
    const tr = trRef.current;
    if (!tr) return;
    const editable = !legacy && boxes.some((b) => b.id === selectedId);
    const node = selectedId && editable ? groupRef.current?.findOne(`#${selectedId}`) : null;
    tr.nodes(node && tool === "select" ? [node] : []);
  }, [selectedId, boxes, tool, legacy]);

  /** Pointer position in image pixels. */
  const imagePoint = () => groupRef.current!.getRelativePointerPosition()!;
  const clampX = (v: number) => Math.min(iw, Math.max(0, v));
  const clampY = (v: number) => Math.min(ih, Math.max(0, v));

  const onWheel = (e: Konva.KonvaEventObject<WheelEvent>) => {
    e.evt.preventDefault();
    const p = e.target.getStage()!.getPointerPosition()!;
    if (e.evt.ctrlKey || e.evt.metaKey) setCam((c) => zoomAt(c, Math.exp(-e.evt.deltaY * 0.01), p.x, p.y));
    else setCam((c) => ({ ...c, x: c.x - e.evt.deltaX, y: c.y - e.evt.deltaY }));
  };

  const clampPoint = (p: { x: number; y: number }): Point => [clampX(p.x), clampY(p.y)];

  const addVertex = (p: Point) => {
    const first = draft[0];
    const near = (a: Point, b: Point, r: number) => distance(a, b) * cam.z <= r;
    setCursorAt(p);
    if (!first) return onDraft([p]);
    if (near(first, p, CLOSE_RADIUS)) {
      if (draft.length >= 3) onClosePolygon(draft);
      return;
    }
    if (near(draft[draft.length - 1], p, 1)) return;
    const next = [...draft, p];
    if (next.length >= MAX_POINTS) onClosePolygon(next);
    else onDraft(next);
  };

  const startVertexDrag = (kind: string, i: number, e: MouseEvent) => {
    const poly = polygons.find((q) => q.id === selectedId);
    if (!poly) return;
    const n = poly.points.length;
    if (kind === "m") {
      if (n >= MAX_POINTS) return;
      const at = midpoint(poly.points[i], poly.points[(i + 1) % n]);
      setLive({ id: poly.id, points: insertAt(poly.points, i + 1, at) });
      setDrag({ id: poly.id, index: i + 1, inserted: true, moved: false, sx: e.clientX, sy: e.clientY });
    } else {
      setLive({ id: poly.id, points: poly.points });
      setDrag({ id: poly.id, index: i, inserted: false, moved: false, sx: e.clientX, sy: e.clientY });
    }
  };

  const onMouseDown = (e: Konva.KonvaEventObject<MouseEvent>) => {
    const handle = HANDLE.exec(e.target.name());
    const onShape = SHAPES.includes(e.target.name()) || handle !== null || e.target.getParent()?.className === "Transformer";
    const wantsPan = space || e.evt.button === 1 || (tool === "select" && !onShape);
    if (wantsPan) {
      if (tool === "select" && !onShape) {
        onSelect(null);
        onVertex(null);
      }
      setPan({ sx: e.evt.clientX, sy: e.evt.clientY, cam });
      return;
    }
    if (e.evt.button !== 0) return;
    if (tool === "select" && handle) startVertexDrag(handle[1], Number(handle[2]), e.evt);
    else if (tool === "polygon" && !pending) {
      e.evt.preventDefault();
      addVertex(clampPoint(imagePoint()));
    } else if (tool === "box") {
      const p = imagePoint();
      setRubber({ x0: clampX(p.x), y0: clampY(p.y), x1: clampX(p.x), y1: clampY(p.y) });
    }
  };

  const onMouseMove = (e: Konva.KonvaEventObject<MouseEvent>) => {
    if (pan) {
      // Pan moves exactly as far as the mouse
      setCam({ ...pan.cam, x: pan.cam.x + e.evt.clientX - pan.sx, y: pan.cam.y + e.evt.clientY - pan.sy });
    } else if (dragRef.current && liveRef.current) {
      const drag = dragRef.current, current = liveRef.current;
      const p = clampPoint(imagePoint());
      const moved = drag.moved || Math.hypot(e.evt.clientX - drag.sx, e.evt.clientY - drag.sy) > 3;
      if (moved !== drag.moved) setDrag({ ...drag, moved });
      if (!touchesNeighbour(current.points, drag.index, p)) setLive({ id: current.id, points: replaceAt(current.points, drag.index, p) });
    } else if (rubberRef.current) {
      const p = imagePoint();
      setRubber({ ...rubberRef.current, x1: clampX(p.x), y1: clampY(p.y) });
    } else if (tool === "polygon" && draft.length > 0) {
      setCursorAt(clampPoint(imagePoint()));
    }
  };

  const onMouseUp = () => {
    const box = rubberRef.current;
    if (box) {
      const x = Math.min(box.x0, box.x1), y = Math.min(box.y0, box.y1);
      const w = Math.abs(box.x1 - box.x0), h = Math.abs(box.y1 - box.y0);
      // Ignore accidental clicks: at least 4 screen pixels each way
      if (w * cam.z > 4 && h * cam.z > 4) {
        onDraw({ x, y, w, h });
      }
    }
    const drag = dragRef.current, current = liveRef.current;
    if (drag && current) {
      if (drag.inserted || drag.moved) onChangePolygons(polygons.map((q) => (q.id === current.id ? { ...q, points: current.points } : q)));
      else onVertex(drag.index);
    }
    setDrag(null);
    setLive(null);
    setRubber(null);
    setPan(null);
  };

  const update = (id: string, patch: Partial<Box>) => onChange(boxes.map((b) => (b.id === id ? { ...b, ...patch } : b)));

  const shown = (q: Polygon): Point[] => (live?.id === q.id ? live.points : q.points);
  const nearFirst = cursorAt !== null && draft.length > 0 && distance(draft[0], cursorAt) * cam.z <= CLOSE_RADIUS;

  const moveWhole = (q: Polygon, node: Konva.Node) => {
    const b = bounds(q.points);
    node.position({ x: Math.min(iw - b.x1, Math.max(-b.x0, node.x())), y: Math.min(ih - b.y1, Math.max(-b.y0, node.y())) });
  };

  const latest = useRef({ onWheel, onMouseDown, onMouseMove, onMouseUp });
  latest.current = { onWheel, onMouseDown, onMouseMove, onMouseUp };

  // Strokes keep the same size on screen at any zoom
  const px = 1 / cam.z;
  const cursor = pan ? "grabbing" : space ? "grab" : tool === "box" || tool === "polygon" ? "crosshair" : "default";
  const grid = 22 * cam.z;

  const selectedBox = tool === "select" && !legacy ? boxes.find((b) => b.id === selectedId) : undefined;
  const selectedPoly = tool === "select" ? polygons.find((q) => q.id === selectedId) : undefined;
  const target: { id: string; x: number; y: number; cls: string } | undefined = pending
    ? pending.kind === "box"
      ? { id: pending.id, x: pending.x, y: pending.y + pending.h, cls: activeClass }
      : { id: pending.id, x: topmost(pending.points)[0], y: topmost(pending.points)[1], cls: activeClass }
    : selectedBox
      ? { id: selectedBox.id, x: selectedBox.x, y: selectedBox.y + selectedBox.h, cls: selectedBox.cls }
      : selectedPoly
        ? { id: selectedPoly.id, x: topmost(selectedPoly.points)[0], y: topmost(selectedPoly.points)[1], cls: selectedPoly.cls }
        : undefined;
  const pickerStyle = target && {
    left: Math.max(8, Math.min(size.w - 248, cam.x + target.x * cam.z)),
    top: Math.max(8, Math.min(size.h - 232, cam.y + target.y * cam.z + 6)),
  };
  const dim = (id: string) => (selectedId && selectedId !== id ? 0.45 : 1);
  const draw = color(activeClass);

  return (
    <div
      ref={wrapRef}
      className="canvas"
      style={{ cursor, backgroundSize: `${grid}px ${grid}px`, backgroundPosition: `${cam.x}px ${cam.y}px` }}
    >
      {size.w > 0 && (
        <Stage
          width={size.w}
          height={size.h}
          onWheel={(e) => latest.current.onWheel(e)}
          onMouseDown={(e) => latest.current.onMouseDown(e)}
          onMouseMove={(e) => latest.current.onMouseMove(e)}
          onMouseUp={() => latest.current.onMouseUp()}
          onMouseLeave={() => latest.current.onMouseUp()}
        >
          <Layer>
            <Group ref={groupRef} x={cam.x} y={cam.y} scaleX={cam.z} scaleY={cam.z}>
              <Rect width={iw} height={ih} shadowColor="black" shadowBlur={60 * px} shadowOpacity={0.5} fill="#000" />
              <KImage image={image} width={iw} height={ih} />

              {boxes.map((b) => (
                <Rect
                  key={b.id}
                  id={b.id}
                  name={legacy ? "legacy" : "box"}
                  x={b.x}
                  y={b.y}
                  width={b.w}
                  height={b.h}
                  stroke={color(b.cls)}
                  strokeWidth={(b.id === selectedId ? 3 : 2) * px}
                  fill={legacy ? undefined : color(b.cls) + "38"}
                  dash={legacy ? [6 * px, 4 * px] : undefined}
                  opacity={dim(b.id)}
                  draggable={tool === "select" && !space && !legacy}
                  onMouseDown={() => tool === "select" && onSelect(b.id)}
                  onDragEnd={(e) => update(b.id, { x: e.target.x(), y: e.target.y() })}
                  onTransformEnd={(e) => {
                    const n = e.target;
                    const patch = { x: n.x(), y: n.y(), w: n.width() * n.scaleX(), h: n.height() * n.scaleY() };
                    n.scaleX(1);
                    n.scaleY(1);
                    update(b.id, patch);
                  }}
                />
              ))}

              {polygons.map((q) => (
                <Line
                  key={q.id}
                  id={q.id}
                  name="poly"
                  points={flat(shown(q))}
                  closed
                  stroke={color(q.cls)}
                  strokeWidth={(q.id === selectedId ? 3 : 2) * px}
                  hitStrokeWidth={10 * px}
                  lineJoin="round"
                  fill={color(q.cls) + "40"}
                  opacity={dim(q.id)}
                  draggable={tool === "select" && !space}
                  onMouseDown={() => tool === "select" && onSelect(q.id)}
                  onDragMove={(e) => moveWhole(q, e.target)}
                  onDragEnd={(e) => {
                    const dx = e.target.x(), dy = e.target.y();
                    e.target.position({ x: 0, y: 0 });
                    onChangePolygons(polygons.map((r) => (r.id === q.id ? { ...r, points: r.points.map(([x, y]): Point => [x + dx, y + dy]) } : r)));
                  }}
                />
              ))}

              {pending?.kind === "box" && (
                <Rect
                  x={pending.x}
                  y={pending.y}
                  width={pending.w}
                  height={pending.h}
                  stroke={draw}
                  fill={draw + "22"}
                  strokeWidth={2 * px}
                  dash={[6 * px, 4 * px]}
                  listening={false}
                />
              )}

              {pending?.kind === "polygon" && (
                <Line points={flat(pending.points)} closed stroke={draw} fill={draw + "22"} strokeWidth={2 * px} dash={[6 * px, 4 * px]} listening={false} />
              )}

              {draft.length > 0 && (
                <>
                  <Line points={flat(cursorAt ? [...draft, cursorAt] : draft)} stroke={draw} strokeWidth={2 * px} dash={[6 * px, 4 * px]} listening={false} />
                  {draft.map((p, i) => (
                    <Circle key={i} x={p[0]} y={p[1]} radius={(i === 0 && nearFirst ? 7 : 4) * px} fill="#fff" stroke={draw} strokeWidth={2 * px} listening={false} />
                  ))}
                </>
              )}

              {selectedPoly && (
                <>
                  {shown(selectedPoly).map((p, i, all) => {
                    const mid = midpoint(p, all[(i + 1) % all.length]);
                    return (
                      <Group key={i}>
                        <Circle name={`mh${i}`} x={mid[0]} y={mid[1]} radius={3.5 * px} fill="#111" stroke="#fff" strokeWidth={1.5 * px} hitStrokeWidth={6 * px} />
                        <Circle name={`vh${i}`} x={p[0]} y={p[1]} radius={5 * px} fill={vertex === i ? "#ffd84a" : "#fff"} stroke="#111" strokeWidth={px} hitStrokeWidth={4 * px} />
                      </Group>
                    );
                  })}
                </>
              )}

              {rubber && (
                <Rect
                  x={Math.min(rubber.x0, rubber.x1)}
                  y={Math.min(rubber.y0, rubber.y1)}
                  width={Math.abs(rubber.x1 - rubber.x0)}
                  height={Math.abs(rubber.y1 - rubber.y0)}
                  stroke={draw}
                  strokeWidth={2 * px}
                  dash={[6 * px, 4 * px]}
                  listening={false}
                />
              )}

              <Transformer ref={trRef} rotateEnabled={false} ignoreStroke anchorSize={8} borderStroke="#ffffff" anchorStroke="#ffffff" anchorFill="#111" anchorCornerRadius={2} />
            </Group>
          </Layer>
        </Stage>
      )}

      {target && pickerStyle && (
        <ClassPicker
          key={target.id}
          classes={classes}
          initial={target.cls}
          style={pickerStyle}
          busy={picking}
          focus={pending !== null}
          onChoose={(choice) => onChoose(target.id, choice)}
          onCancel={onCancelPick}
        />
      )}

      {below && <div className="below">{below}</div>}
    </div>
  );
}
