import { useState } from "react";
import { useNavigate } from "react-router";
import { api, unwrap } from "../../api/client";
import { refresh } from "../../api/queries";
import { ActionForm } from "../../components/ActionForm";
import { Field } from "../../components/Field";
import { parseEnv } from "../../lib/env";
import { slugify } from "../../lib/format";
import { RepoPicker, type Repo } from "./RepoPicker";

const MANY_BRANCHES = 8;
const LONGEST_NAME = 40;

export function ConnectForm() {
  const [repo, setRepo] = useState<Repo | null>(null);
  return (
    <section className="cell">
      <div>
        <h2>Deploy from GitHub</h2>
        <p className="soft about">
          Choose a repository and its branches. Every push deploys by itself, with nothing to add to
          the repository.
        </p>
      </div>
      <RepoPicker onFound={setRepo} />
      {repo && <BranchForm key={repo.repo} repo={repo} />}
    </section>
  );
}

/** The default branch gets the repository's name, the others add their own. */
function suggestName(repo: Repo, branch: string): string {
  const base = slugify(repo.repo.split("/")[1] ?? "").slice(0, 28) || "app";
  const name = branch === repo.default ? base : `${base}-${slugify(branch)}`;
  return name.slice(0, LONGEST_NAME).replace(/-+$/, "");
}

function BranchForm({ repo }: { repo: Repo }) {
  const navigate = useNavigate();
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(repo.branches.slice(0, 1)));
  const [names, setNames] = useState<Record<string, string>>({});
  const [filter, setFilter] = useState("");
  const [env, setEnv] = useState("");
  const [root, setRoot] = useState("");
  const [port, setPort] = useState("");
  const [dockerfile, setDockerfile] = useState("");

  const nameOf = (branch: string) => names[branch] ?? suggestName(repo, branch);
  const toggle = (branch: string) => {
    const next = new Set(chosen);
    if (!next.delete(branch)) next.add(branch);
    setChosen(next);
  };
  const deploy = async () => {
    const branches = repo.branches
      .filter((branch) => chosen.has(branch))
      .map((branch) => ({ branch, name: nameOf(branch).trim() }));
    if (!branches.length) throw new Error("Choose at least one branch.");
    const body = {
      repo: repo.repo,
      branches,
      root,
      port: port ? Number(port) : null,
      env: parseEnv(env),
      dockerfile,
      auto: true,
    };
    const { apps } = await unwrap(api.POST("/api/repos/deploy", { body }));
    await refresh("tenant");
    void navigate(apps.length === 1 ? `/apps/${apps[0]}` : "/apps");
  };

  return (
    <ActionForm action={deploy} submit="Deploy" busy="Connecting…">
      <div>
        <h3>Branches</h3>
        <p className="soft about">
          Each branch you choose becomes its own app with its own address and settings, and deploys
          again on every push to it.
        </p>
      </div>
      {repo.branches.length > MANY_BRANCHES && (
        <input
          type="search"
          placeholder="Filter Branches"
          aria-label="Filter branches"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      )}
      <div className="branches">
        {repo.branches
          .filter((b) => chosen.has(b) || b.toLowerCase().includes(filter.toLowerCase()))
          .map((branch) => (
            <div key={branch} className="branch">
              <label>
                <input
                  type="checkbox"
                  checked={chosen.has(branch)}
                  onChange={() => toggle(branch)}
                />
                <span className="mono">{branch}</span>
                {branch === repo.default && <span className="soft small">default</span>}
              </label>
              <input
                aria-label={`App name for ${branch}`}
                spellCheck={false}
                autoCapitalize="none"
                disabled={!chosen.has(branch)}
                value={nameOf(branch)}
                onChange={(e) => setNames({ ...names, [branch]: e.target.value })}
              />
            </div>
          ))}
      </div>
      <Field
        label="Environment Variables"
        hint="Paste a .env file, or leave empty. Every chosen branch starts with these, and you can change them per app later."
      >
        <textarea
          rows={5}
          className="mono"
          spellCheck={false}
          placeholder={"DATABASE_URL=postgres://…\nAPI_KEY=…"}
          value={env}
          onChange={(e) => setEnv(e.target.value)}
        />
      </Field>
      <details>
        <summary>Folder, Port and Dockerfile</summary>
        <div className="inner">
          <Field
            label="Folder"
            hint="Only if the project is not in the main folder of the repository."
          >
            <input
              placeholder="The main folder"
              spellCheck={false}
              value={root}
              onChange={(e) => setRoot(e.target.value)}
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
          <Field label="Dockerfile">
            <textarea
              rows={8}
              className="mono"
              spellCheck={false}
              placeholder="Leave empty to use the one in the repository, or let Cheesecake write one"
              value={dockerfile}
              onChange={(e) => setDockerfile(e.target.value)}
            />
          </Field>
        </div>
      </details>
    </ActionForm>
  );
}
