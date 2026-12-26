import { useMemo, useState, type ReactNode } from "react";
import type { Project } from "../../lib/project";
import { ProjectContext } from "./project-context";

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [project, setProject] = useState<Project | null>(null);
  const state = useMemo(() => ({ project, setProject }), [project]);
  return <ProjectContext value={state}>{children}</ProjectContext>;
}
