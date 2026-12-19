import { useState } from "react";
import { fileUrl, type ProjectSummary, type Status } from "./api";
import { TypePill } from "./ProjectType";
import { Link } from "./route";
import { timeAgo } from "./time";

const BAR: [Status, string, string][] = [
  ["done", "d", "done"],
  ["in_progress", "p", "in progress"],
  ["in_review", "s", "in review"],
  ["todo", "t", "to do"],
];

const num = (n: number) => n.toLocaleString("en-US");

export function totalOf(p: ProjectSummary) {
  const c = p.image_counts;
  return c.todo + c.in_progress + c.in_review + c.done;
}

function FolderIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z" />
    </svg>
  );
}

export { FolderIcon };

function Cover({ imageId }: { imageId: string | null }) {
  const [failed, setFailed] = useState(false);
  return (
    <div className="cover">
      {imageId && !failed ? (
        <img src={fileUrl(imageId)} alt="" loading="lazy" onError={() => setFailed(true)} />
      ) : (
        <FolderIcon />
      )}
    </div>
  );
}

function Foot({ p, total, unlabeled }: { p: ProjectSummary; total: number; unlabeled: number }) {
  if (total === 0) return <span className="none">No images</span>;
  if (unlabeled === 0 || !p.first_unlabeled_image_id) {
    return (
      <span className="go done">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true">
          <path d="M5 12l5 5 9-10" />
        </svg>
        All labeled
      </span>
    );
  }
  return <Link to={`/projects/${p.id}/images/${p.first_unlabeled_image_id}`} className="go">Go to first unlabeled</Link>;
}

export function ProjectCard({ p }: { p: ProjectSummary }) {
  const c = p.image_counts;
  const total = totalOf(p);
  const labeled = c.done + c.in_review;
  const pct = total === 0 ? 0 : Math.floor((labeled / total) * 100);
  const label = BAR.map(([s, , text]) => `${c[s]} ${text}`).join(", ");
  return (
    <li className="card">
      <Cover imageId={p.cover_image_id} />
      <div className="body">
        <div className="namerow">
          <Link to={`/projects/${p.id}`} className="name open" title={p.name}>{p.name}</Link>
          <TypePill type={p.type} />
        </div>
        <div className="edited">edited {timeAgo(p.edited_at)}</div>
        <div className="nums">
          <b>{num(total)}</b> {total === 1 ? "image" : "images"} · <b>{num(labeled)}</b> labeled
          <span className="pct">{pct}%</span>
        </div>
        <div className="bar" role="img" aria-label={label}>
          {total === 0 ? <i className="t" style={{ flex: 1 }} /> : BAR.map(([s, k]) => c[s] > 0 && <i key={s} className={k} style={{ flex: c[s] }} />)}
        </div>
        <div className="foot"><Foot p={p} total={total} unlabeled={c.todo + c.in_progress} /></div>
      </div>
    </li>
  );
}
