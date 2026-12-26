import { createContext, useContext } from "react";
import type { Project } from "../../lib/project";

interface ProjectState {
  /** What someone dropped or chose, on its way to the deploy page. */
  project: Project | null;
  setProject: (project: Project | null) => void;
}

export const ProjectContext = createContext<ProjectState>({
  project: null,
  setProject: () => undefined,
});

export const useProject = () => useContext(ProjectContext);
