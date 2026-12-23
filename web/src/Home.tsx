import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { listProjects, type ProjectSummary } from "./api";
import { ProjectCard, FolderIcon, totalOf } from "./ProjectCard";
import { NewProject } from "./NewProject";
import { HomeRail, Shell } from "./Shell";

type State = { kind: "loading" } | { kind: "error" } | { kind: "ready"; projects: ProjectSummary[] };
type Sort = "edited" | "name" | "created";

const SORTS: [Sort, string][] = [
  ["edited", "Last edited"],
  ["name", "Name"],
  ["created", "Created"],
];

const num = (n: number) => n.toLocaleString("en-US");
const LEGEND = [
  ["d", "Done"],
  ["p", "In progress"],
  ["s", "In review"],
  ["t", "To do"],
] as const;

function sortProjects(projects: ProjectSummary[], sort: Sort): ProjectSummary[] {
  if (sort === "created") return projects;
  const copy = [...projects];
  if (sort === "name") return copy.sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
  return copy.sort((a, b) => b.edited_at - a.edited_at);
}

function PlusIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

function NewButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="btn primary newbtn" onClick={onClick}>
      <PlusIcon />
      New project
    </button>
  );
}

function EmptyState({ onNew }: { onNew: () => void }) {
  return (
    <div className="emptywrap">
      <div className="blank">
        <div className="ic"><FolderIcon /></div>
        <p>No projects yet. Create one to start labeling.</p>
        <NewButton onClick={onNew} />
      </div>
    </div>
  );
}

function Projects({ projects, onNew }: { projects: ProjectSummary[]; onNew: () => void }) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>("edited");
  const search = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
      const el = document.activeElement;
      if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement) return;
      e.preventDefault();
      search.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const images = useMemo(() => projects.reduce((n, p) => n + totalOf(p), 0), [projects]);
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matching = q ? projects.filter((p) => p.name.toLowerCase().includes(q)) : projects;
    return sortProjects(matching, sort);
  }, [projects, query, sort]);

  const onSearchKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Escape") return;
    setQuery("");
    e.currentTarget.blur();
  };

  return (
    <div className="page">
      <div className="titlebar">
        <h1>Projects</h1>
        <span>{num(projects.length)} {projects.length === 1 ? "project" : "projects"} · {num(images)} {images === 1 ? "image" : "images"}</span>
        <span className="legend">
          {LEGEND.map(([k, text]) => <span key={k}><i className={k} />{text}</span>)}
        </span>
      </div>
      <div className="toolbar">
        <label className="search">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>
          <input
            ref={search}
            type="search"
            placeholder="Search projects"
            aria-label="Search projects"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onSearchKey}
          />
          <kbd aria-hidden="true">/</kbd>
        </label>
        <label className="sort">
          Sort
          <select value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
            {SORTS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </label>
        <NewButton onClick={onNew} />
      </div>
      {shown.length === 0 ? (
        <p className="nomatch">No projects match "{query.trim()}".</p>
      ) : (
        <ul className="grid">{shown.map((p) => <ProjectCard key={p.id} p={p} />)}</ul>
      )}
    </div>
  );
}

export function Home() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [creating, setCreating] = useState(false);
  const openForm = () => setCreating(true);
  useEffect(() => {
    listProjects().then(
      (projects) => setState({ kind: "ready", projects }),
      () => setState({ kind: "error" }),
    );
  }, []);

  return (
    <Shell rail={<HomeRail />}>
      <main>
        {state.kind === "loading" && <p className="empty pad">Loading...</p>}
        {state.kind === "error" && <p className="empty pad">Cannot reach the server. Check that gazerbeam is running and reload.</p>}
        {state.kind === "ready" && (state.projects.length === 0 ? <EmptyState onNew={openForm} /> : <Projects projects={state.projects} onNew={openForm} />)}
        {creating && state.kind === "ready" && <NewProject onClose={() => setCreating(false)} />}
      </main>
    </Shell>
  );
}
