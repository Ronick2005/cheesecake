import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { api, unwrap, type Role, type Schemas } from "../../api/client";
import { refresh, tenantQuery } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { ActionForm } from "../../components/ActionForm";
import { ConfirmButton } from "../../components/ConfirmButton";
import { SecretDialog } from "../../components/Copy";
import { Frame, PageHead } from "../../components/Frame";
import { QueryState } from "../../components/QueryState";
import { Table } from "../../components/Table";
import { aOrAn, capitalize } from "../../lib/format";
import { useAction } from "../../lib/hooks";
import { toast } from "../../lib/toast";
import { useSession, useTenant } from "../../session/context";

type Tenant = Schemas["Tenant"];

const ROLES: Record<Role, string> = {
  contributor: "Contributor: deploy and edit apps",
  reader: "Reader: look only",
  owner: "Owner: everything, plus members",
};
const roles = Object.keys(ROLES) as Role[];

export function MembersPage() {
  const { slug } = useTenant();
  const tenant = useQuery(tenantQuery(slug));
  return (
    <Frame title="Members">
      <PageHead title="Members" />
      <QueryState query={tenant}>
        {(data) => {
          const isOwner = data.role === "owner";
          return (
            <>
              {isOwner && <InviteForm tenant={data} />}
              <MemberTable tenant={data} isOwner={isOwner} />
              {data.invites.length > 0 && <InviteTable tenant={data} />}
              {isOwner && <DeleteTenant tenant={data} />}
            </>
          );
        }}
      </QueryState>
    </Frame>
  );
}

function InviteForm({ tenant }: { tenant: Tenant }) {
  const [role, setRole] = useState<Role>("contributor");
  const [created, setCreated] = useState<Schemas["NewInvite"] | null>(null);
  const create = async () => {
    const params = { path: { slug: tenant.slug } };
    setCreated(await unwrap(api.POST("/api/tenants/{slug}/invites", { params, body: { role } })));
    await refresh("tenant", tenant.slug);
  };
  return (
    <section className="block">
      <header>
        <h2>Invite Someone</h2>
        <p className="soft">
          Each link works for one person, within 7 days. They create an account or sign in with it.
        </p>
      </header>
      <ActionForm className="cell row" action={create} submit="Create Invite Link" busy="Creating…">
        <select
          aria-label="Role for the invite"
          value={role}
          onChange={(e) => setRole(e.target.value as Role)}
        >
          {roles.map((r) => (
            <option key={r} value={r}>
              {ROLES[r]}
            </option>
          ))}
        </select>
      </ActionForm>
      {created && (
        <SecretDialog
          title="Invite Link"
          text={`Send this to one person. It makes them ${aOrAn(created.role)} ${created.role} in ${tenant.name}, and is shown only now.`}
          value={`${window.location.origin}/#/invite/${created.code}`}
          onClose={() => setCreated(null)}
        />
      )}
    </section>
  );
}

function MemberTable({ tenant, isOwner }: { tenant: Tenant; isOwner: boolean }) {
  const { me } = useSession();
  return (
    <section className="block">
      <Table columns={["Member", "Role", ""]} empty="Nobody yet.">
        {tenant.members.map((member) => (
          <tr key={member.user}>
            <td>
              <strong>{member.user}</strong>
            </td>
            <td>
              {isOwner ? (
                <RolePicker slug={tenant.slug} member={member} />
              ) : (
                capitalize(member.role)
              )}
            </td>
            <td className="end">
              {(isOwner || member.user === me.user) && (
                <RemoveMember tenant={tenant} user={member.user} />
              )}
            </td>
          </tr>
        ))}
      </Table>
    </section>
  );
}

function RolePicker({ slug, member }: { slug: string; member: Schemas["Member"] }) {
  const { busy, run } = useAction();
  const [wanted, setWanted] = useState(member.role); // shown while the server saves it
  const change = (role: Role) => {
    setWanted(role);
    return run(async () => {
      const params = { path: { slug, name: member.user } };
      await api.POST("/api/tenants/{slug}/members/{name}", { params, body: { role } });
      toast(`${member.user} is now ${aOrAn(role)} ${role}`);
      await Promise.all([refresh("tenant", slug), refresh("me")]);
    });
  };
  return (
    <select
      aria-label={`Role of ${member.user}`}
      value={busy ? wanted : member.role}
      disabled={busy}
      onChange={(e) => void change(e.target.value as Role)}
    >
      {roles.map((r) => (
        <option key={r} value={r}>
          {capitalize(r)}
        </option>
      ))}
    </select>
  );
}

function RemoveMember({ tenant, user }: { tenant: Tenant; user: string }) {
  const { me } = useSession();
  const isSelf = user === me.user;
  const remove = async () => {
    const params = { path: { slug: tenant.slug, name: user } };
    await api.DELETE("/api/tenants/{slug}/members/{name}", { params });
    await Promise.all([isSelf && refresh("me"), refresh("tenant", tenant.slug)]);
  };
  return (
    <ConfirmButton
      label={isSelf ? "Leave" : "Remove"}
      title={isSelf ? `Leave ${tenant.name}?` : `Remove ${user}?`}
      text="Access to this tenant's apps ends straight away. The apps keep running."
      confirm={isSelf ? "Leave" : "Remove"}
      action={remove}
    />
  );
}

function InviteTable({ tenant }: { tenant: Tenant }) {
  const cancel = async (id: number) => {
    const params = { path: { slug: tenant.slug, invite_id: id } };
    await api.DELETE("/api/tenants/{slug}/invites/{invite_id}", { params });
    await refresh("tenant", tenant.slug);
  };
  return (
    <section className="block">
      <header>
        <h2>Unused Invites</h2>
      </header>
      <Table columns={["Role", "Created By", "Expires", ""]} empty="None.">
        {tenant.invites.map((invite) => (
          <tr key={invite.id}>
            <td>{capitalize(invite.role)}</td>
            <td>{invite.created_by}</td>
            <td>{new Date(invite.expires * 1000).toLocaleDateString()}</td>
            <td className="end">
              <ActionButton busy="Cancelling…" action={() => cancel(invite.id)}>
                Cancel
              </ActionButton>
            </td>
          </tr>
        ))}
      </Table>
    </section>
  );
}

function DeleteTenant({ tenant }: { tenant: Tenant }) {
  const navigate = useNavigate();
  const remove = async () => {
    await api.DELETE("/api/tenants/{slug}", { params: { path: { slug: tenant.slug } } });
    void navigate("/apps");
    await refresh("me");
  };
  return (
    <section className="block">
      <header>
        <h2>Delete Tenant</h2>
        <p className="soft">
          {tenant.name} has {tenant.apps} of at most {tenant.max_apps} apps. Delete them before
          deleting the tenant.
        </p>
      </header>
      <div className="cell row">
        <ConfirmButton
          className="danger"
          disabled={tenant.apps > 0}
          label="Delete Tenant"
          title={`Delete ${tenant.name}?`}
          text="Members lose access and its activity history is removed."
          confirm="Delete Tenant"
          typed={tenant.slug}
          action={remove}
        />
      </div>
    </section>
  );
}
