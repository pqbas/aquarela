import type { ReactNode } from "react";
import type { ProjectType } from "./api";

type Meta = { name: string; short: string; line: string; icon: ReactNode };

const svg = (children: ReactNode) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
    {children}
  </svg>
);

export const TYPES: Record<ProjectType, Meta> = {
  detection: {
    name: "Object detection",
    short: "Detection",
    line: "Draw boxes around each object.",
    icon: svg(<rect x="4" y="5" width="16" height="14" rx="1" />),
  },
  segmentation: {
    name: "Segmentation",
    short: "Segmentation",
    line: "Outline each object with a polygon.",
    icon: svg(<path d="M5 9l7-5 7 6-3 9H8z" />),
  },
  classification: {
    name: "Classification",
    short: "Classification",
    line: "Give each image one class.",
    icon: svg(<path d="M3 12V4h8l10 10-8 8z M7.5 8.5h.01" />),
  },
};

export const TYPE_ORDER: ProjectType[] = ["detection", "segmentation", "classification"];

export function TypePill({ type }: { type: ProjectType }) {
  const t = TYPES[type];
  return (
    <span className="pill">
      {t.icon}
      {t.short}
    </span>
  );
}

export function SoonNote({ type }: { type: ProjectType }) {
  if (type === "detection") return null;
  return <p className="soon">{TYPES[type].short} tools are coming soon. You can draw boxes for now.</p>;
}
