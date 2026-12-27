import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { inviteQuery, queryClient, refresh } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { Gate } from "../../components/Gate";
import { aOrAn } from "../../lib/format";
import { useTitle } from "../../lib/hooks";
import { useSession } from "../../session/context";
import { tenantSlug } from "../../session/tenant";

export function InvitePage() {
  const { code = "" } = useParams();
  const { me } = useSession();
  const navigate = useNavigate();
  const invite = useQuery(inviteQuery(code));
  useTitle("Invite");

  if (invite.error) {
    return (
      <Gate>
        <h1>Invite</h1>
        <p className="error">{invite.error.message}</p>
        <Link to="/apps">Go to Your Apps</Link>
      </Gate>
    );
  }
  if (!invite.data) return null;
  const { tenant, role, by } = invite.data;
  const accept = async () => {
    const params = { path: { code } };
    const { slug } = await unwrap(api.POST("/api/invites/{code}", { params }));
    await refresh("me");
    tenantSlug.set(slug);
    void navigate("/apps");
    queryClient.removeQueries({ queryKey: ["invite"] });
  };
  return (
    <Gate>
      <h1>Join {tenant}</h1>
      <p>
        {by} invited you as {aOrAn(role)} {role}. You are signed in as {me.user}.
      </p>
      <div className="choices">
        <ActionButton className="main-action" busy="Joining…" action={accept}>
          Join {tenant}
        </ActionButton>
        <Link className="button" to="/apps">
          Not Now
        </Link>
      </div>
    </Gate>
  );
}
