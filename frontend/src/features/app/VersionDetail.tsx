import { useQuery } from "@tanstack/react-query";
import type { Schemas, Version } from "../../api/client";
import { changesQuery } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { Ago } from "../../components/Ago";
import { Facts } from "../../components/Facts";
import { OutLink } from "../../components/OutLink";
import { QueryState } from "../../components/QueryState";
import { Status } from "../../components/Status";
import { formatDuration, formatSize, plural } from "../../lib/format";
import { useSession } from "../../session/context";
import { makeLive, openPreview } from "./actions";
import { useApp } from "./app-context";
import { OutputButton } from "./OutputButton";
import { SOURCES } from "./sources";

export function VersionDetail({ version }: { version: Version }) {
  const app = useApp();
  const { canEdit } = useSession();
  const canSwitch = canEdit && version.status === "ok";
  const isNewer = version.id > (app.deployment ?? 0);
  return (
    <>
      <div className="title">
        <h2>Version {version.id}</h2>
        <Status value={version.status} />
      </div>
      {version.note && <p className="lead">{version.note}</p>}
      <div className="row">
        {canSwitch && (
          <ActionButton
            className="main-action"
            busy="Switching…"
            action={() => makeLive(app.name, version.id)}
          >
            {isNewer ? "Make It Live" : "Go Back to This"}
          </ActionButton>
        )}
        {canSwitch && app.preview?.id !== version.id && (
          <ActionButton busy="Opening preview…" action={() => openPreview(app.name, version.id)}>
            Preview
          </ActionButton>
        )}
        <OutputButton app={app.name} version={version.id} />
      </div>
      <Facts
        items={[
          [
            "Deployed",
            <>
              <Ago at={version.created} /> by {version.user}
            </>,
          ],
          ["From", SOURCES[version.source]],
          ["Commit", version.commit_sha && <Commit sha={version.commit_sha} />],
          ["Type", version.kind],
          ["Took", formatDuration(version.seconds)],
          ["Upload", version.size && formatSize(version.size)],
        ]}
      />
      {version.status === "expired" && (
        <p className="soft">
          This version's files were cleaned up, so it can no longer be opened. The five newest
          working versions are kept.
        </p>
      )}
      <div>
        <h3>What Changed</h3>
        <Changes app={app.name} version={version.id} />
      </div>
    </>
  );
}

function Commit({ sha }: { sha: string }) {
  const { source } = useApp();
  const short = sha.slice(0, 7);
  if (!source) return short;
  return (
    <OutLink className="mono" href={`https://github.com/${source.repo}/commit/${sha}`}>
      {short}
    </OutLink>
  );
}

function Changes({ app, version }: { app: string; version: number }) {
  const changes = useQuery(changesQuery(app, version));
  if (changes.isPending) return <p className="soft">Comparing files…</p>;
  return <QueryState query={changes}>{(data) => <ChangedFiles changes={data} />}</QueryState>;
}

function ChangedFiles({ changes }: { changes: Schemas["Changes"] }) {
  const { known, since, files, counts } = changes;
  if (!known) {
    return (
      <p className="soft">
        Not recorded. Versions deployed from now on show their changed files here.
      </p>
    );
  }
  if (!counts) {
    return <p className="soft">The first recorded version, with {plural(files, "file")}.</p>;
  }
  if (!(counts.added + counts.changed + counts.removed)) {
    return <p className="soft">The same files as version {since}.</p>;
  }
  return (
    <>
      <p className="soft small">Compared with version {since}</p>
      {(["changed", "added", "removed"] as const).map(
        (kind) =>
          counts[kind] > 0 && (
            <details key={kind} open={counts[kind] <= 12}>
              <summary>
                {counts[kind]} {kind}
              </summary>
              <ul className={`files ${kind}`}>
                {changes[kind].map((file) => (
                  <li key={file}>{file}</li>
                ))}
              </ul>
              {counts[kind] > changes[kind].length && (
                <p className="soft small">And {counts[kind] - changes[kind].length} more.</p>
              )}
            </details>
          ),
      )}
    </>
  );
}
