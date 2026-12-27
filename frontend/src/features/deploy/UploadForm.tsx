import { useState, type SyntheticEvent } from "react";
import { useNavigate } from "react-router";
import { refresh } from "../../api/queries";
import { Field } from "../../components/Field";
import { formatSize, plural, slugify } from "../../lib/format";
import { projectKind, projectSize, type Project } from "../../lib/project";
import { useSession } from "../../session/context";
import { useProject } from "./project-context";
import { uploadProject } from "./upload";

interface Props {
  app: string | undefined;
  project: Project;
}

/** Name and send a folder or zip that was picked in the browser. */
export function UploadForm({ app, project }: Props) {
  const { me, config } = useSession();
  const { setProject } = useProject();
  const navigate = useNavigate();
  const [name, setName] = useState(app ?? slugify(project.name).slice(0, 40));
  const [note, setNote] = useState("");
  const [port, setPort] = useState("");
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const size = projectSize(project);
  const kind = projectKind(project);
  const isTooBig = size > me.max_upload;
  const isBlocked = isTooBig || !kind || progress !== null;

  const submit = async (event: SyntheticEvent<HTMLFormElement, SubmitEvent>) => {
    event.preventDefault();
    const button = event.nativeEvent.submitter as HTMLButtonElement | null;
    setError(null);
    setProgress(0);
    try {
      const isPreview = button?.value === "preview";
      await uploadProject({ app: name, project, note, port, isPreview, onProgress: setProgress });
      setProject(null);
      await refresh("app", name);
      void navigate(`/apps/${name}`);
    } catch (e) {
      setError((e as Error).message);
      setProgress(null);
    }
  };

  return (
    <form className="cell block" onSubmit={(event) => void submit(event)}>
      <div className="setting">
        <div>
          <strong>{kind ?? "Not a project Cheesecake recognises"}</strong>
          <div className="soft small">
            {project.zip?.name ?? plural(project.files.length, "file")}, {formatSize(size)}
          </div>
        </div>
        <button type="button" onClick={() => setProject(null)}>
          Choose Another
        </button>
      </div>
      {!kind && (
        <p className="error">
          Add a Dockerfile, package.json, requirements.txt or index.html to the main folder of the
          project.
        </p>
      )}
      {isTooBig && (
        <p className="error">This is over the {formatSize(me.max_upload)} upload limit.</p>
      )}
      {project.secrets.length > 0 && (
        <p className="notice">
          Left out to keep secrets safe: {project.secrets.join(", ")}. Add those values under
          Settings after deploying.
        </p>
      )}
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      <Field
        label="Name"
        hint={
          config.domain
            ? `Opens at ${name || "name"}.${config.domain}`
            : "Lowercase letters, digits and dashes."
        }
      >
        <input
          required
          readOnly={!!app}
          pattern="[a-z][a-z0-9\-]{1,38}[a-z0-9]"
          title="3 to 40 lowercase letters, digits and dashes, starting with a letter"
          spellCheck={false}
          autoCapitalize="none"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </Field>
      <Field label="Note" hint="Shown in the version history.">
        <input
          maxLength={200}
          placeholder={app ? "What changed?" : "First version"}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </Field>
      <Field
        label="Port Inside the Container"
        hint="Only needed if a Dockerfile has no EXPOSE line."
      >
        <input
          type="number"
          min={1}
          max={65535}
          placeholder="Found automatically"
          value={port}
          onChange={(e) => setPort(e.target.value)}
        />
      </Field>
      {progress !== null && <progress max={1} value={progress} aria-label="Upload" />}
      <div className="row">
        <button className="main-action" type="submit" disabled={isBlocked}>
          Deploy
        </button>
        {app && (
          <button type="submit" value="preview" disabled={isBlocked}>
            Open as Preview
          </button>
        )}
      </div>
    </form>
  );
}
