import type { Point } from "./types";

export const MIN_POINTS = 3;
export const MAX_POINTS = 1000;
export const CLOSE_RADIUS = 8;

export const flat = (points: Point[]): number[] => points.flatMap((p) => p);

export const distance = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);

export const midpoint = (a: Point, b: Point): Point => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];

export const topmost = (points: Point[]): Point => points.reduce((top, p) => (p[1] < top[1] ? p : top), points[0]);

export const bounds = (points: Point[]) => {
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  return { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys) };
};

export const insertAt = (points: Point[], index: number, point: Point): Point[] => [...points.slice(0, index), point, ...points.slice(index)];

export const removeAt = (points: Point[], index: number): Point[] => points.filter((_, i) => i !== index);

export const replaceAt = (points: Point[], index: number, point: Point): Point[] => points.map((p, i) => (i === index ? point : p));

/** True when moving vertex `index` to `point` would leave two equal neighbours. */
export const touchesNeighbour = (points: Point[], index: number, point: Point): boolean => {
  const n = points.length;
  const prev = points[(index + n - 1) % n];
  const next = points[(index + 1) % n];
  return distance(prev, point) === 0 || distance(next, point) === 0;
};
