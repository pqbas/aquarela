// Everything is stored in image pixels. The screen never leaks into the data.

export type Box = {
  id: string;
  cls: string;
  x: number;
  y: number;
  w: number;
  h: number;
};

export type LabelClass = {
  id: string;
  name: string;
  color: string;
  key: string;
  shapes: number;
};

export type Point = [number, number];

export type Polygon = {
  id: string;
  cls: string;
  points: Point[];
};

export type Tool = "select" | "box" | "polygon";

/** Pan (x, y) in screen pixels and zoom (z) as a scale factor. */
export type Camera = { x: number; y: number; z: number };

export type Rectangle = { x: number; y: number; w: number; h: number };

/** A shape that was just drawn and is waiting for its class. It is not saved yet. */
export type Pending = { id: string } & ({ kind: "box" } & Rectangle | { kind: "polygon"; points: Point[] });
