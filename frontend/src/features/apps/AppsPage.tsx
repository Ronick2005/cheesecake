import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router";
import type { App } from "../../api/client";
import { appsQuery } from "../../api/queries";
import { Shelf } from "../../cake/Shelf";
import { Ago } from "../../components/Ago";
import { AppAddress } from "../../components/AppAddress";
import { Frame } from "../../components/Frame";
import { QueryState } from "../../components/QueryState";
import { Status } from "../../components/Status";
import { Table } from "../../components/Table";
import { formatPercent, plural } from "../../lib/format";
import { useSession, useTenant } from "../../session/context";
import { useProject } from "../deploy/project-context";
import { useDropTarget } from "../deploy/useDropTarget";
import { WaysToDeploy } from "../deploy/WaysToDeploy";
import { headline } from "./headline";

/** Home: the cake in slabs, and the same apps as a table. */
export function AppsPage() {
  const { canEdit } = useSession();
  const { slug } = useTenant();
  const apps = useQuery(appsQuery(slug));
  return (
    <Frame title="Apps">
      {apps.data && <Hero apps={apps.data} />}
      <QueryState query={apps}>
        {(list) => {
          if (list.length) return <AppTable apps={list} />;
          return canEdit ? <WaysToDeploy /> : <p className="soft">No apps yet.</p>;
        }}
      </QueryState>
    </Frame>
  );
}

function Hero({ apps }: { apps: App[] }) {
  const { canEdit, config, tenant } = useSession();
  const { setProject } = useProject();
  const navigate = useNavigate();
  const drop = useDropTarget((project) => {
    setProject(project);
    void navigate("/new");
  });
  const free = Math.max(config.max_apps - apps.length, 0);
  let room = `${config.max_apps} slabs, one for each app you deploy.`;
  if (apps.length && free)
    room = `Room for ${plural(free, "more app", "more apps")} in ${tenant?.name}.`;
  else if (apps.length) room = `${tenant?.name} is full. Delete an app to make room.`;
  return (
    <section
      className={canEdit && drop.isOver ? "stage over" : "stage"}
      {...(canEdit && drop.handlers)}
    >
      <div className="stage-text">
        <h1>{headline(apps)}</h1>
        <div>
          <p className="soft">{room}</p>
          {canEdit && free > 0 && (
            <Link className="button main-action" to="/new">
              New App
            </Link>
          )}
        </div>
      </div>
      <Shelf apps={apps} capacity={config.max_apps} />
    </section>
  );
}

function AppTable({ apps }: { apps: App[] }) {
  return (
    <Table columns={["App", "Status", "Address", "Up Today", "Last Deployed"]} empty="No apps yet.">
      {apps.map((app) => {
        const detail = [app.source?.branch, app.note].filter(Boolean).join(": ");
        return (
          <tr key={app.name}>
            <td>
              <Link className="name" to={`/apps/${app.name}`}>
                {app.name}
              </Link>
              {detail && <div className="soft small clip">{detail}</div>}
            </td>
            <td>
              <Status value={app.status} />
              {app.preview && <div className="small soft">Preview of {app.preview.id} open</div>}
            </td>
            <td className="full">{app.deployment && <AppAddress app={app} />}</td>
            <td className="desk">{formatPercent(app.uptime)}</td>
            <td className="full">
              {app.at && (
                <span>
                  <Ago at={app.at} />
                  <span className="soft"> by {app.by}</span>
                </span>
              )}
            </td>
          </tr>
        );
      })}
    </Table>
  );
}
