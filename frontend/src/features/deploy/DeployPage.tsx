import { Link, useParams } from "react-router";
import { Frame, PageHead } from "../../components/Frame";
import { useSession } from "../../session/context";
import { useProject } from "./project-context";
import { UploadForm } from "./UploadForm";
import { WaysToDeploy } from "./WaysToDeploy";

/** A new app, or with a name in the address, a new version of that app. */
export function DeployPage() {
  const { name } = useParams();
  const { canEdit } = useSession();
  const { project } = useProject();
  const title = name ? `New version of ${name}` : "New app";
  let content = <WaysToDeploy app={name} />;
  if (project) content = <UploadForm app={name} project={project} />;
  if (!canEdit) {
    content = (
      <p className="soft">
        You need the contributor role in an approved tenant to deploy.{" "}
        <Link to="/apps">Go to your apps</Link>
      </p>
    );
  }
  return (
    <Frame title={title}>
      <PageHead title={title} />
      {content}
    </Frame>
  );
}
