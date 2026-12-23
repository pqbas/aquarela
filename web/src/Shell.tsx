import type { ReactNode } from "react";
import { Link } from "./route";

type ShellProps = {
  crumb?: ReactNode;
  rail: ReactNode;
  tabs?: ReactNode;
  action?: ReactNode;
  panel?: boolean;
  children: ReactNode;
};

export function Shell({ crumb, rail, tabs, action, panel, children }: ShellProps) {
  return (
    <div className={`app${panel ? " with-panel" : ""}`}>
      <header>
        <Link to="/" className="logo"><i />Telescope</Link>
        {crumb && <nav className="crumb" aria-label="Breadcrumb">{crumb}</nav>}
        {tabs}
        <div className="spacer" />
        {action}
      </header>
      <nav className="tools" aria-label="Tools">{rail}</nav>
      {children}
    </div>
  );
}

export function HomeRail() {
  return (
    <Link to="/" className="tool on" aria-label="Projects home" aria-current="page">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path d="M4 11l8-7 8 7v8a1 1 0 01-1 1h-4v-6H9v6H5a1 1 0 01-1-1z" />
      </svg>
    </Link>
  );
}

export function ProjectTabs({ projectId, current }: { projectId: string; current: "images" | "classes" }) {
  return (
    <nav className="tabs" aria-label="Project sections">
      <Link to={`/projects/${projectId}`} aria-current={current === "images" ? "page" : undefined}>Images</Link>
      <Link to={`/projects/${projectId}/classes`} aria-current={current === "classes" ? "page" : undefined}>Classes</Link>
    </nav>
  );
}
