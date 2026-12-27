import { useRef } from "react";
import { useNavigate } from "react-router";
import { Snippet } from "../../components/Copy";
import { toProject, type Project } from "../../lib/project";
import { useSession } from "../../session/context";
import { InstallSteps } from "../account/InstallSteps";
import { ConnectForm } from "./ConnectForm";
import { useProject } from "./project-context";
import { useDropTarget } from "./useDropTarget";

/** GitHub, a dropped folder, or the terminal. With an app: only ways to give it a new version. */
export function WaysToDeploy({ app }: { app?: string | undefined }) {
  return (
    <div className="ways">
      {!app && <ConnectForm />}
      <DropZone app={app} />
      <div className="cell disclosures">
        <details>
          <summary>From Your Terminal</summary>
          <div className="inner">
            <InstallSteps />
            <DeployCommands app={app} />
          </div>
        </details>
        {!app && (
          <details>
            <summary>Where can I find my settings and Dockerfiles?</summary>
            <p className="inner">
              Open an app after it is created. Environment variables are under Settings. The branch,
              folder and Dockerfile are under Source.
            </p>
          </details>
        )}
      </div>
    </div>
  );
}

function DropZone({ app }: { app: string | undefined }) {
  const { setProject } = useProject();
  const navigate = useNavigate();
  const folderInput = useRef<HTMLInputElement>(null);
  const zipInput = useRef<HTMLInputElement>(null);
  const take = (project: Project) => {
    setProject(project);
    void navigate(app ? `/new/${app}` : "/new");
  };
  const takeFiles = (list: FileList | null) => {
    const files = [...(list ?? [])];
    if (!files.length) return;
    take(toProject(files.map((file) => ({ path: file.webkitRelativePath || file.name, file }))));
  };
  const drop = useDropTarget(take);
  return (
    <div className={drop.isOver ? "cell zone over" : "cell zone"} {...drop.handlers}>
      <div>
        <h2>{app ? `Drop the new version of ${app} here` : "Or drop a project folder here"}</h2>
        <p className="soft about">
          A Dockerfile, Node.js, Python or plain HTML project. A .zip works too.
        </p>
      </div>
      <div className="row">
        <button className="main-action" type="button" onClick={() => folderInput.current?.click()}>
          Choose Folder
        </button>
        <button type="button" onClick={() => zipInput.current?.click()}>
          Choose .zip
        </button>
      </div>
      <input
        ref={folderInput}
        type="file"
        webkitdirectory=""
        multiple
        className="offscreen"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => takeFiles(e.target.files)}
      />
      <input
        ref={zipInput}
        type="file"
        accept=".zip"
        className="offscreen"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => takeFiles(e.target.files)}
      />
    </div>
  );
}

function DeployCommands({ app }: { app: string | undefined }) {
  const { me, tenant } = useSession();
  // ch starts in the first tenant, so only others have to be chosen.
  const isFirst = me.tenants[0]?.slug === tenant?.slug;
  const lines = [
    "cd my-project",
    !isFirst && `ch tenant use ${tenant?.slug}`,
    app ? `ch up --name ${app}` : "ch up",
  ];
  return (
    <>
      <p>Then deploy from your project folder:</p>
      <Snippet text={lines.filter(Boolean).join("\n")} />
      <p className="soft">Add --preview to try a version at its own address before it goes live.</p>
    </>
  );
}
