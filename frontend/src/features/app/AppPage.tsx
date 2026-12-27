import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useParams } from "react-router";
import { api, type AppDetail } from "../../api/client";
import { appQuery, refresh } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { AppAddress, useAppUrl } from "../../components/AppAddress";
import { CopyButton } from "../../components/Copy";
import { Frame } from "../../components/Frame";
import { OutLink } from "../../components/OutLink";
import { QueryState } from "../../components/QueryState";
import { Status } from "../../components/Status";
import { toast } from "../../lib/toast";
import { useSession, useTenant } from "../../session/context";
import { tenantSlug } from "../../session/tenant";
import { closePreview, deployNewest, makeLive } from "./actions";
import { DeploymentProgress } from "./DeploymentProgress";
import { branchUrl } from "./sources";

const TABS: [string, string][] = [
  ["Versions", ""],
  ["Health", "health"],
  ["Logs", "logs"],
  ["Settings", "settings"],
  ["Source", "source"],
];

const isChanging = (app: AppDetail) => ["deploying", "updating"].includes(app.status);

export function AppPage() {
  const { name = "" } = useParams();
  const app = useQuery(appQuery(name));
  return (
    <Frame title={name}>
      <QueryState query={app}>{(data) => <AppContent key={data.name} app={data} />}</QueryState>
      {app.error && !app.data && (
        <p>
          <Link to="/apps">Go to Your Apps</Link>
        </p>
      )}
    </Frame>
  );
}

function AppContent({ app }: { app: AppDetail }) {
  const tenant = useTenant();
  // A link can lead to an app in another tenant of the same person.
  useEffect(() => {
    if (app.tenant !== tenant.slug) tenantSlug.set(app.tenant);
  }, [app.tenant, tenant.slug]);

  // Keeps showing the outcome after the server is done with the deployment.
  const [watched, setWatched] = useState(app.baking?.id);
  if (app.baking && app.baking.id !== watched) setWatched(app.baking.id);

  return (
    <>
      <div className="head">
        <Summary app={app} />
        <AppActions app={app} />
      </div>
      {app.source?.error && (
        <div className="error" role="alert">
          {app.source.error}
        </div>
      )}
      {app.preview && <PreviewBar app={app} preview={app.preview} />}
      <nav className="segments app-tabs" aria-label="App">
        {TABS.map(([label, path]) => (
          <NavLink key={label} to={`/apps/${app.name}${path && `/${path}`}`} end>
            {label}
          </NavLink>
        ))}
      </nav>
      {watched && <DeploymentProgress key={watched} app={app} version={watched} />}
      <Outlet context={app} />
    </>
  );
}

function Summary({ app }: { app: AppDetail }) {
  const url = useAppUrl(app);
  return (
    <div>
      <div className="title">
        <h1>{app.name}</h1>
        <Status value={app.status} />
      </div>
      {app.deployment && (
        <div className="address">
          <AppAddress app={app} />
          {url && <CopyButton text={url} label="Copy address" />}
        </div>
      )}
      {app.source && (
        <div className="soft small">
          {app.source.auto ? "Deploys on every push to " : "Connected to "}
          <OutLink href={branchUrl(app.source)}>
            {app.source.repo}, {app.source.branch}
          </OutLink>
        </div>
      )}
    </div>
  );
}

function AppActions({ app }: { app: AppDetail }) {
  const { canEdit } = useSession();
  const url = useAppUrl(app);
  const canChange = canEdit && !isChanging(app);
  return (
    <div className="row">
      {canChange && app.deployment && <PowerButtons app={app} />}
      {canChange &&
        (app.source ? (
          <ActionButton busy="Starting…" action={() => deployNewest(app.name)}>
            Deploy Latest Commit
          </ActionButton>
        ) : (
          <Link className="button" to={`/new/${app.name}`}>
            New Version
          </Link>
        ))}
      {app.deployment && url && (
        <OutLink className="button main-action" href={url}>
          Open App
        </OutLink>
      )}
    </div>
  );
}

function PowerButtons({ app }: { app: AppDetail }) {
  const run = async (action: "start" | "stop" | "restart", done: string) => {
    const params = { path: { name: app.name, action } };
    await api.POST("/api/apps/{name}/{action}", { params });
    toast(`${app.name} ${done}`);
    await refresh("app", app.name);
  };
  if (app.status === "stopped") {
    return (
      <ActionButton key="start" busy="Starting…" action={() => run("start", "started")}>
        Start
      </ActionButton>
    );
  }
  return (
    <>
      <ActionButton key="restart" busy="Restarting…" action={() => run("restart", "restarted")}>
        Restart
      </ActionButton>
      <ActionButton key="stop" busy="Stopping…" action={() => run("stop", "stopped")}>
        Stop
      </ActionButton>
    </>
  );
}

type Preview = NonNullable<AppDetail["preview"]>;

function PreviewBar({ app, preview }: { app: AppDetail; preview: Preview }) {
  const { canEdit } = useSession();
  const url = useAppUrl(preview);
  const until = new Date(preview.expires * 1000).toLocaleTimeString([], {
    hour: "numeric",
    minute: "2-digit",
  });
  return (
    <div className="preview">
      <div>
        <strong>Version {preview.id} is open as a preview</strong>
        <div className="small">
          Until {until}. It uses this app's settings, but none of its saved data.
        </div>
      </div>
      <div className="row">
        {url && (
          <OutLink className="button" href={url}>
            Open Preview
          </OutLink>
        )}
        {canEdit && !isChanging(app) && (
          <>
            {preview.id !== app.deployment && (
              <ActionButton
                className="main-action"
                busy="Switching…"
                action={() => makeLive(app.name, preview.id)}
              >
                Make It Live
              </ActionButton>
            )}
            <ActionButton busy="Closing…" action={() => closePreview(app.name)}>
              Close Preview
            </ActionButton>
          </>
        )}
      </div>
    </div>
  );
}
