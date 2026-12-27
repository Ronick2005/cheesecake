import { useQuery } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef } from "react";
import type { AppDetail, Schemas } from "../../api/client";
import { deploymentQuery, refresh } from "../../api/queries";
import { lastWords, plainText } from "../../lib/log";
import { toast } from "../../lib/toast";

const STEPS = ["Get code", "Build", "Start", "Live"];
const STAGES = ["unpack", "build", "start"];

/** Building takes most of the time, so it gets most of the bar. */
function shareDone({ stage, progress }: Schemas["DeploymentLog"]): number {
  if (stage === "build") return 0.1 + 0.7 * (progress ?? 0);
  return stage === "start" ? 0.88 : 0.05;
}

interface Props {
  app: AppDetail;
  version: number;
}

/** A deployment as it happens, wherever it was started from. Stays open if it fails. */
export function DeploymentProgress({ app, version }: Props) {
  const { data } = useQuery(deploymentQuery(app.name, version));
  const status = data?.status ?? "building";
  const wasBuilding = useRef(false);
  useEffect(() => {
    if (status === "building") {
      wasBuilding.current = true;
      return;
    }
    if (wasBuilding.current && status !== "failed") toast(`Version ${version} is ready`);
    wasBuilding.current = false;
    void refresh("app", app.name);
  }, [status, version, app.name]);

  if (status === "building") return <Building version={version} deployment={data} />;
  if (status !== "failed" || !data) return null;
  return (
    <section className="cell bake failed" role="alert">
      <h2>Version {version} did not go live</h2>
      <p>
        {app.deployment
          ? "The version that was running is still live."
          : "Fix the problem below and deploy again."}
      </p>
      <pre className="short" tabIndex={0}>
        {lastWords(plainText(data.log))}
      </pre>
    </section>
  );
}

interface BuildingProps {
  version: number;
  deployment: Schemas["DeploymentLog"] | undefined;
}

function Building({ version, deployment }: BuildingProps) {
  const current = Math.max(STAGES.indexOf(deployment?.stage ?? ""), 0);
  return (
    <section className="cell bake" aria-live="polite">
      <h2>Deploying version {version}</h2>
      <ol className="steps">
        {STEPS.map((step, index) => (
          <li
            key={step}
            className={index < current ? "done" : index === current ? "now" : ""}
            aria-current={index === current ? "step" : undefined}
          >
            {step}
          </li>
        ))}
      </ol>
      <progress max={1} value={deployment ? shareDone(deployment) : 0} aria-label="Progress" />
      <details>
        <summary>Output</summary>
        <LiveOutput text={plainText(deployment?.log ?? "")} />
      </details>
    </section>
  );
}

/** Follows new lines, unless someone has scrolled up to read. */
function LiveOutput({ text }: { text: string }) {
  const box = useRef<HTMLPreElement>(null);
  const isAtEnd = useRef(true);
  useLayoutEffect(() => {
    if (box.current && isAtEnd.current) box.current.scrollTop = box.current.scrollHeight;
  }, [text]);
  return (
    <pre
      ref={box}
      className="short"
      tabIndex={0}
      aria-label="Output"
      onScroll={(event) => {
        const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
        isAtEnd.current = scrollHeight - scrollTop - clientHeight < 40;
      }}
    >
      {text}
    </pre>
  );
}
