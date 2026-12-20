import type { Box, LabelClass, Polygon } from "./canvas/types";

export type Status = "todo" | "in_progress" | "in_review" | "done";
export type BoxShape = { id: string; class_id: string; type: "box"; x: number; y: number; w: number; h: number };
export type PolygonShape = { id: string; class_id: string; type: "polygon"; points: [number, number][] };
export type PointShape = { id: string; class_id: string; type: "point"; x: number; y: number };
export type OtherShape = PointShape;
export type Shape = BoxShape | PolygonShape | PointShape;
export type ImageInfo = { id: string; name: string; width: number; height: number; status: Status };
export type GridImage = ImageInfo & { shapes: Shape[] };
export type ImageCounts = Record<Status, number>;
export type ProjectType = "detection" | "segmentation" | "classification";
export type Project = { id: string; name: string; type: ProjectType; path: string; image_counts: ImageCounts };
export type ProjectSummary = Project & {
  image_counts: ImageCounts;
  edited_at: number;
  cover_image_id: string | null;
  first_unlabeled_image_id: string | null;
};

const isBox = (s: Shape): s is BoxShape => s.type === "box";
const isPolygon = (s: Shape): s is PolygonShape => s.type === "polygon";
type ApiClass = { id: string; name: string; color: string; key: string | null; shapes: number };

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string | null = null,
    public details: Record<string, number> | null = null,
  ) {
    super(`API error ${status}`);
  }
}

type ErrorBody = { error?: { code?: string; details?: Record<string, number> } };

async function failure(res: Response): Promise<ApiError> {
  const body = (await res.json().catch(() => ({}))) as ErrorBody;
  return new ApiError(res.status, body.error?.code ?? null, body.error?.details ?? null);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json" } : undefined,
  });
  if (!res.ok) throw await failure(res);
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const send = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

export const fileUrl = (imageId: string) => `/api/images/${imageId}/file`;
export const thumbnailUrl = (imageId: string) => `/api/images/${imageId}/thumbnail`;

export type ImagePage = { items: GridImage[]; next: string | null };

export function listImages(projectId: string, status: Status | null, cursor: string | null, limit: number): Promise<ImagePage> {
  const q = new URLSearchParams({ limit: String(limit), include: "shapes" });
  if (status) q.set("status", status);
  if (cursor) q.set("cursor", cursor);
  return request<ImagePage>(`/projects/${projectId}/images?${q}`);
}

export async function getProject(projectId: string): Promise<Project | null> {
  try {
    return await request<Project>(`/projects/${projectId}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export const listProjects = () => request<ProjectSummary[]>("/projects");

const toClass = (c: ApiClass): LabelClass => ({ id: c.id, name: c.name, color: c.color, key: c.key ?? "", shapes: c.shapes });

export async function loadClasses(projectId: string): Promise<LabelClass[]> {
  const classes = await request<ApiClass[]>(`/projects/${projectId}/classes`);
  return classes.map(toClass);
}

export type ClassPatch = { name?: string; color?: string; key?: string | null; position?: number };

export async function createClass(projectId: string, name: string): Promise<LabelClass> {
  return toClass(await request<ApiClass>(`/projects/${projectId}/classes`, send("POST", { name })));
}

export async function patchClass(projectId: string, classId: string, patch: ClassPatch): Promise<LabelClass> {
  return toClass(await request<ApiClass>(`/projects/${projectId}/classes/${classId}`, send("PATCH", patch)));
}

export const deleteClass = (projectId: string, classId: string, withLabels: boolean) =>
  request<void>(`/projects/${projectId}/classes/${classId}${withLabels ? "?with_labels=true" : ""}`, { method: "DELETE" });

export async function loadShapes(imageId: string) {
  const res = await request<{ version: number; shapes: Shape[] }>(`/images/${imageId}/annotations`);
  const boxes: Box[] = res.shapes.filter(isBox).map((s) => ({ id: s.id, cls: s.class_id, x: s.x, y: s.y, w: s.w, h: s.h }));
  const polygons: Polygon[] = res.shapes.filter(isPolygon).map((s) => ({ id: s.id, cls: s.class_id, points: s.points }));
  const others = res.shapes.filter((s): s is OtherShape => s.type === "point");
  return { version: res.version, boxes, polygons, others };
}

export async function saveShapes(imageId: string, version: number, boxes: Box[], polygons: Polygon[], others: OtherShape[]) {
  const drawnBoxes: Shape[] = boxes.map((b) => ({ id: b.id, class_id: b.cls, type: "box", x: b.x, y: b.y, w: b.w, h: b.h }));
  const drawnPolygons: Shape[] = polygons.map((p) => ({ id: p.id, class_id: p.cls, type: "polygon", points: p.points }));
  const shapes = [...drawnBoxes, ...drawnPolygons, ...others];
  const res = await request<{ version: number }>(`/images/${imageId}/annotations`, send("PUT", { version, shapes }));
  return { version: res.version, shapes };
}

export const setStatus = (imageId: string, status: Status) =>
  request<ImageInfo>(`/images/${imageId}`, send("PATCH", { status }));

export const createProject = (name: string, type: ProjectType) => request<Project>("/projects", send("POST", { name, type }));

export type UploadFailure = { file: string; error: { code: string; message: string } };
export type UploadResult = { added: ImageInfo[]; failed: UploadFailure[] };

export async function uploadImages(projectId: string, files: File[]): Promise<UploadResult> {
  const body = new FormData();
  for (const file of files) body.append("files", file, file.name);
  const res = await fetch(`/api/projects/${projectId}/images`, { method: "POST", body });
  if (!res.ok) throw await failure(res);
  return res.json() as Promise<UploadResult>;
}
