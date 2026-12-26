import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, type AppDetail, type Schemas } from "../../api/client";
import { dockerfileQuery, refresh } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { ActionForm } from "../../components/ActionForm";
import { ConfirmButton } from "../../components/ConfirmButton";
import { Field } from "../../components/Field";
import { OutLink } from "../../components/OutLink";
import { QueryState } from "../../components/QueryState";
import { useAction } from "../../lib/hooks";
import { toast } from "../../lib/toast";
import { useSession } from "../../session/context";
import { RepoPicker, type Repo } from "../deploy/RepoPicker";
import { useApp } from "./app-context";
import { branchUrl } from "./sources";

export function SourceTab() {
  const app = useApp();
  const { canEdit } = useSession();
  const dockerfile = useQuery(dockerfileQuery(app.name));
  return (
    <>
      <section className="block">
        <h2>GitHub</h2>
        {app.source ? (
          <Connected app={app} source={app.source} canEdit={canEdit} />
        ) : canEdit ? (
          <>
            <p className="soft">
              Connect a branch, and every push to it deploys this app by itself. Its address,
              settings and saved data stay the same.
            </p>
            <ConnectBranch app={app} />
          </>
        ) : (
          <p className="soft">Not connected.</p>
        )}
      </section>
      <section className="block">
        <h2>Dockerfile</h2>
        <QueryState query={dockerfile}>
          {(data) => (
            <DockerfileEditor
              key={dockerfile.dataUpdatedAt}
              name={app.name}
              dockerfile={data}
              canEdit={canEdit}
            />
          )}
        </QueryState>
      </section>
    </>
  );
}

interface ConnectedProps {
  app: AppDetail;
  source: Schemas["Source"];
  canEdit: boolean;
}

function Connected({ app, source, canEdit }: ConnectedProps) {
  const disconnect = async () => {
    await api.DELETE("/api/apps/{name}/source", { params: { path: { name: app.name } } });
    toast("Disconnected");
    await refresh("app", app.name);
  };
  return (
    <>
      <p>
        Connected to{" "}
        <OutLink href={branchUrl(source)}>
          {source.repo}, {source.branch}
        </OutLink>
        {source.root && `, folder ${source.root}`}.
      </p>
      {canEdit && (
        <>
          <AutoDeploy app={app.name} isOn={source.auto} />
          <details className="way">
            <summary>Change the repository, branch or folder</summary>
            <ConnectBranch app={app} />
          </details>
          <div className="row spaced">
            <Link className="button" to="/new">
              Deploy another branch
            </Link>
            <ConfirmButton
              className="danger"
              label="Disconnect"
              title="Disconnect GitHub?"
              text="The app keeps running. New pushes no longer deploy."
              confirm="Disconnect"
              action={disconnect}
            />
          </div>
        </>
      )}
    </>
  );
}

function AutoDeploy({ app, isOn }: { app: string; isOn: boolean }) {
  const { busy, run } = useAction();
  const [wanted, setWanted] = useState(isOn); // shown while the server saves it
  const change = async (auto: boolean) => {
    await api.POST("/api/apps/{name}/source", { params: { path: { name: app } }, body: { auto } });
    await refresh("app", app);
    toast(auto ? "Every push deploys by itself" : "Pushes no longer deploy by themselves");
  };
  return (
    <label className="row">
      <input
        type="checkbox"
        checked={busy ? wanted : isOn}
        disabled={busy}
        onChange={(e) => {
          const auto = e.target.checked;
          setWanted(auto);
          void run(() => change(auto));
        }}
      />
      Deploy on every push
    </label>
  );
}

function ConnectBranch({ app }: { app: AppDetail }) {
  const [repo, setRepo] = useState<Repo | null>(null);
  return (
    <>
      <RepoPicker initial={app.source?.repo} onFound={setRepo} />
      {repo && <BranchForm key={repo.repo} app={app} repo={repo} />}
    </>
  );
}

function BranchForm({ app, repo }: { app: AppDetail; repo: Repo }) {
  const navigate = useNavigate();
  const current = app.source?.branch;
  const [branch, setBranch] = useState(
    current && repo.branches.includes(current) ? current : (repo.default ?? repo.branches[0] ?? ""),
  );
  const [root, setRoot] = useState(app.source?.root ?? "");
  const save = async () => {
    const params = { path: { name: app.name } };
    const body = { repo: repo.repo, branch, root };
    await api.POST("/api/apps/{name}/source", { params, body });
    toast(`Deploying ${repo.repo}, ${branch}`);
    await refresh("app", app.name);
    void navigate(`/apps/${app.name}`);
  };
  return (
    <ActionForm action={save} submit="Save and deploy" busy="Saving…">
      <Field label="Branch">
        <select value={branch} onChange={(e) => setBranch(e.target.value)}>
          {repo.branches.map((b) => (
            <option key={b}>{b}</option>
          ))}
        </select>
      </Field>
      <Field label="Folder" hint="Only if the project is not in the main folder of the repository.">
        <input
          placeholder="The main folder"
          spellCheck={false}
          value={root}
          onChange={(e) => setRoot(e.target.value)}
        />
      </Field>
    </ActionForm>
  );
}

interface EditorProps {
  name: string;
  dockerfile: Schemas["DockerfileView"];
  canEdit: boolean;
}

function DockerfileEditor({ name, dockerfile, canEdit }: EditorProps) {
  const { custom, used } = dockerfile;
  const [text, setText] = useState(custom || used);
  const { busy, run } = useAction();
  const save = async (next: string, done: string) => {
    const params = { path: { name } };
    await api.POST("/api/apps/{name}/dockerfile", { params, body: { text: next } });
    toast(done);
    await refresh("dockerfile", name);
  };
  let explanation = "Write one here to use it instead of the project's own.";
  if (used) {
    explanation =
      "The one used for the latest version. Change it here to use your own instead, without touching the project.";
  }
  if (custom) {
    explanation = "This Dockerfile is kept here and used instead of the project's own.";
  }
  return (
    <>
      <p className="soft">{explanation}</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void run(() => save(text, "Saved. It is used from the next deployment on."));
        }}
      >
        <textarea
          rows={14}
          className="mono"
          spellCheck={false}
          aria-label="Dockerfile"
          placeholder="FROM node:24-slim"
          readOnly={!canEdit}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        {canEdit && (
          <div className="row spaced">
            <button className="main-action" type="submit" disabled={busy}>
              {busy ? "Saving…" : "Save Dockerfile"}
            </button>
            {custom && (
              <ActionButton
                busy="Removing…"
                action={() =>
                  save("", "The project's own Dockerfile is used from the next deployment on.")
                }
              >
                Use the project's own
              </ActionButton>
            )}
          </div>
        )}
      </form>
    </>
  );
}
