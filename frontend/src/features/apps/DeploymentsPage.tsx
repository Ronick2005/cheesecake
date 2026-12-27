import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { deploymentsQuery } from "../../api/queries";
import { Ago } from "../../components/Ago";
import { Frame, PageHead } from "../../components/Frame";
import { QueryState } from "../../components/QueryState";
import { Status } from "../../components/Status";
import { Table } from "../../components/Table";
import { formatDuration } from "../../lib/format";
import { useSession, useTenant } from "../../session/context";
import { OutputButton } from "../app/OutputButton";
import { SOURCES } from "../app/sources";

export function DeploymentsPage() {
  const { canEdit } = useSession();
  const { slug } = useTenant();
  const versions = useQuery(deploymentsQuery(slug));
  return (
    <Frame title="Deployments">
      <PageHead title="Deployments">
        {canEdit && (
          <Link className="button main-action" to="/new">
            New App
          </Link>
        )}
      </PageHead>
      <QueryState query={versions}>
        {(list) => (
          <Table
            columns={["App", "Version", "Status", "Deployed", "Took", ""]}
            empty="Nothing deployed yet."
          >
            {list.map((version) => {
              const source = SOURCES[version.source];
              return (
                <tr key={version.id}>
                  <td>
                    <Link className="name" to={`/apps/${version.app}?version=${version.id}`}>
                      {version.app}
                    </Link>
                  </td>
                  <td>
                    Version {version.id}
                    {version.note && <div className="soft small clip">{version.note}</div>}
                  </td>
                  <td>
                    <Status value={version.status} />
                  </td>
                  <td>
                    <Ago at={version.created} />
                    <div className="soft small">
                      by {version.user}
                      {source && ` from ${source}`}
                    </div>
                  </td>
                  <td>{formatDuration(version.seconds)}</td>
                  <td className="end">
                    <OutputButton app={version.app} version={version.id} />
                  </td>
                </tr>
              );
            })}
          </Table>
        )}
      </QueryState>
    </Frame>
  );
}
