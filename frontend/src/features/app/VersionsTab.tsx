import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import type { Version } from "../../api/client";
import { historyQuery } from "../../api/queries";
import { Layer, LayerBase } from "../../cake/Layer";
import { Ago } from "../../components/Ago";
import { QueryState } from "../../components/QueryState";
import { Status } from "../../components/Status";
import { useApp } from "./app-context";
import { VersionDetail } from "./VersionDetail";

/** The app as a layer cake: every layer is a version that can be opened. */
export function VersionsTab() {
  const app = useApp();
  const history = useQuery(historyQuery(app));
  return (
    <QueryState query={history}>
      {(list) => {
        const versions = list.filter((version) => version.id !== app.baking?.id);
        if (versions.length) return <Stack versions={versions} />;
        return app.baking ? null : <p className="soft">No versions yet.</p>;
      }}
    </QueryState>
  );
}

function Stack({ versions }: { versions: Version[] }) {
  const [params, setParams] = useSearchParams();
  const wanted = Number(params.get("version"));
  const chosen =
    versions.find((v) => v.id === wanted) ??
    versions.find((v) => v.status === "live") ??
    versions[0];
  const choose = (id: number) => {
    setParams({ version: String(id) }, { replace: true });
    const detail = document.getElementById("version-detail");
    // On narrow screens it is under the stack.
    if (detail && detail.getBoundingClientRect().top > window.innerHeight / 2) {
      detail.scrollIntoView({ block: "start" });
    }
  };
  return (
    <div className="split">
      <div className="stack">
        {versions.map((version, index) => (
          <button
            key={version.id}
            type="button"
            className="version"
            aria-pressed={version === chosen}
            onClick={() => choose(version.id)}
          >
            <Layer version={version} index={index} />
            <span className="version-text">
              <span className="clip">{version.note || `Version ${version.id}`}</span>
              <span className="small soft">
                <Ago at={version.created} /> by {version.user}
              </span>
            </span>
            <Status value={version.status} />
          </button>
        ))}
        <LayerBase />
      </div>
      <section id="version-detail" className="cell detail" aria-live="polite">
        {chosen && <VersionDetail version={chosen} />}
      </section>
    </div>
  );
}
