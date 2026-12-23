import { useCallback, useEffect, useState } from "react";
import { getProject, type ImageInfo, type Project } from "./api";
import { ProjectView } from "./App";
import { ClassesPage } from "./ClassesPage";
import { Grid } from "./Grid";
import { forgetMemory } from "./gridMemory";
import { appendImages, forgetProject } from "./imageStore";
import { HomeRail, Shell } from "./Shell";
import { Link } from "./route";
import { UploadPanel } from "./upload/UploadPanel";
import { useUpload } from "./upload/useUpload";

type State = { kind: "loading" } | { kind: "missing" } | { kind: "error" } | { kind: "ready"; project: Project };

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <Shell rail={<HomeRail />}>
      <div className="notice">{children}</div>
    </Shell>
  );
}

export function ProjectScope({ projectId, imageId, view }: { projectId: string; imageId: string | null; view: "images" | "classes" }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  const refresh = useCallback(() => {
    getProject(projectId).then(
      (project) => setState(project ? { kind: "ready", project } : { kind: "missing" }),
      () => setState((s) => (s.kind === "ready" ? s : { kind: "error" })),
    );
  }, [projectId]);

  useEffect(() => {
    refresh();
    return () => {
      forgetProject(projectId);
      forgetMemory(projectId);
    };
  }, [projectId, refresh]);

  const onAdded = useCallback(
    (added: ImageInfo[]) => {
      appendImages(projectId, added);
      setState((s) => (s.kind === "ready" ? { kind: "ready", project: { ...s.project, image_counts: { ...s.project.image_counts, todo: s.project.image_counts.todo + added.length } } } : s));
    },
    [projectId],
  );
  const upload = useUpload(projectId, onAdded);
  const panel = <UploadPanel view={upload.view} onCancel={upload.cancel} onRetry={upload.retry} onClose={upload.dismiss} />;

  if (state.kind === "missing") return <Notice><h2>Project not found</h2><Link to="/">Back to projects</Link></Notice>;
  if (state.kind === "error") {
    return (
      <Notice>
        <Link to="/">Projects</Link>
        <p className="empty">Cannot reach the server. Check that Gazerbeam is running and reload.</p>
      </Notice>
    );
  }
  if (state.kind === "loading") {
    return (
      <Notice>
        <Link to="/">Projects</Link>
        <p className="empty">Loading...</p>
      </Notice>
    );
  }
  if (view === "classes") return <ClassesPage project={state.project} />;
  if (imageId) return <ProjectView project={state.project} imageId={imageId} panel={panel} />;
  return <Grid project={state.project} refresh={refresh} onFiles={upload.start} panel={panel} />;
}
