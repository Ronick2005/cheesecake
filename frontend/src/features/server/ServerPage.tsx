import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { overviewQuery, refresh, securityLogQuery } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { AppAddress } from "../../components/AppAddress";
import { ConfirmButton } from "../../components/ConfirmButton";
import { SecretDialog } from "../../components/Copy";
import { Facts } from "../../components/Facts";
import { Frame, PageHead } from "../../components/Frame";
import { QueryState } from "../../components/QueryState";
import { SecurityLog } from "../../components/SecurityLog";
import { Status } from "../../components/Status";
import { Table } from "../../components/Table";
import { formatGigabytes, formatPercent, plural } from "../../lib/format";
import { toast } from "../../lib/toast";
import { useSession } from "../../session/context";
import { tenantSlug } from "../../session/tenant";

type Overview = Schemas["Overview"];
type TenantRow = Schemas["TenantSummary"];
type UserRow = Schemas["UserSummary"];

export function ServerPage() {
  const { me } = useSession();
  const overview = useQuery({ ...overviewQuery, enabled: me.admin });
  if (!me.admin) return <Navigate to="/apps" replace />;
  return (
    <Frame title="Server">
      <PageHead title="Server" />
      <QueryState query={overview}>
        {(data) => (
          <>
            <HostFacts host={data.host} />
            <TenantTable tenants={data.tenants} />
            <AppTable apps={data.apps} tenants={data.tenants} />
            <UserTable users={data.users} />
            <Log />
          </>
        )}
      </QueryState>
    </Frame>
  );
}

function Log() {
  const events = useQuery(securityLogQuery);
  return (
    <section className="block wide">
      <h2>Security Log</h2>
      <p className="soft">Sign-ins and changes to accounts, for 180 days. This shows the newest.</p>
      <QueryState query={events}>
        {(data) => <SecurityLog events={data} showUser empty="Nothing yet." />}
      </QueryState>
    </section>
  );
}

function HostFacts({ host }: { host: Schemas["Host"] }) {
  const memory =
    host.mem_total &&
    `${formatGigabytes(host.mem_used ?? 0)} of ${formatGigabytes(host.mem_total)}`;
  return (
    <section className="block wide">
      <div className="cell">
        <Facts
          items={[
            ["Memory in Use", memory],
            [
              "Disk in Use",
              `${formatGigabytes(host.disk_used)} of ${formatGigabytes(host.disk_total)}`,
            ],
            ["Load", `${host.load.toFixed(2)} on ${plural(host.cpus, "processor")}`],
          ]}
        />
      </div>
    </section>
  );
}

function TenantTable({ tenants }: { tenants: TenantRow[] }) {
  const navigate = useNavigate();
  const open = (slug: string) => {
    tenantSlug.set(slug);
    void navigate("/apps");
  };
  return (
    <section className="block wide">
      <h2>Tenants</h2>
      <Table columns={["Tenant", "Status", "Owners", "Apps", ""]} empty="No tenants yet.">
        {tenants.map((tenant) => (
          <tr key={tenant.slug}>
            <td>
              <button className="link" onClick={() => open(tenant.slug)}>
                {tenant.name}
              </button>
            </td>
            <td>
              <Status value={tenant.status} />
            </td>
            <td>{tenant.owners}</td>
            <td>{plural(tenant.apps, "app")}</td>
            <td className="end">
              <span className="row">
                <TenantActions tenant={tenant} />
              </span>
            </td>
          </tr>
        ))}
      </Table>
    </section>
  );
}

function TenantActions({ tenant: { slug, name, status } }: { tenant: TenantRow }) {
  const params = { path: { slug } };
  const change = async (next: "active" | "suspended", done: string) => {
    await api.POST("/api/admin/tenants/{slug}", { params, body: { status: next } });
    toast(`${name} ${done}`);
    await Promise.all([refresh("admin"), refresh("me"), refresh("tenant", slug)]);
  };
  const reject = async () => {
    await api.DELETE("/api/tenants/{slug}", { params });
    await refresh("admin");
  };
  if (status === "active") {
    return (
      <ConfirmButton
        label="Suspend"
        title={`Suspend ${name}?`}
        text="Its apps stop and nobody can deploy to it until you resume it."
        confirm="Suspend"
        action={() => change("suspended", "suspended")}
      />
    );
  }
  if (status === "suspended") {
    return (
      <ActionButton
        className="main-action"
        busy="Resuming…"
        action={() => change("active", "resumed")}
      >
        Resume
      </ActionButton>
    );
  }
  return (
    <>
      <ActionButton
        className="main-action"
        busy="Approving…"
        action={() => change("active", "approved")}
      >
        Approve
      </ActionButton>
      <ConfirmButton
        className="danger"
        label="Reject"
        title={`Reject ${name}?`}
        text="The tenant is deleted. The person keeps their account and can ask again."
        confirm="Reject"
        action={reject}
      />
    </>
  );
}

function AppTable({ apps, tenants }: Pick<Overview, "apps" | "tenants">) {
  const names = new Map(tenants.map((t) => [t.slug, t.name]));
  return (
    <section className="block wide">
      <h2>All Apps</h2>
      <Table
        columns={["App", "Status", "Up Today", "Tenant", "Address"]}
        empty="No apps on this server yet."
      >
        {apps.map((app) => (
          <tr key={app.name}>
            <td>
              <Link className="name" to={`/apps/${app.name}`}>
                {app.name}
              </Link>
            </td>
            <td>
              <Status value={app.status} />
            </td>
            <td>{formatPercent(app.uptime)}</td>
            <td>{names.get(app.tenant)}</td>
            <td>{app.deployment && <AppAddress app={app} />}</td>
          </tr>
        ))}
      </Table>
    </section>
  );
}

function UserTable({ users }: { users: UserRow[] }) {
  const { me } = useSession();
  const [reset, setReset] = useState<{ name: string; password: string } | null>(null);
  return (
    <section className="block wide">
      <h2>Users</h2>
      <Table columns={["User", "Two-Step", "Tenants", ""]} empty="No users yet.">
        {users.map((user) => (
          <tr key={user.name}>
            <td>
              <strong>{user.name}</strong>
              {user.admin && <span className="soft"> server admin</span>}
            </td>
            <td>
              {user.two_step ? (
                <span className="status good">On</span>
              ) : (
                <span className="status warn">Not yet</span>
              )}
            </td>
            <td>{user.tenants ?? <span className="soft">None</span>}</td>
            <td className="end">
              {user.name !== me.user && (
                <UserActions
                  name={user.name}
                  hasTwoStep={user.two_step}
                  onReset={(password) => setReset({ name: user.name, password })}
                />
              )}
            </td>
          </tr>
        ))}
      </Table>
      {reset && (
        <SecretDialog
          title="Temporary Password"
          text={`Give this to ${reset.name}. They can change it on their account page.`}
          value={reset.password}
          onClose={() => setReset(null)}
        />
      )}
    </section>
  );
}

interface UserActionsProps {
  name: string;
  hasTwoStep: boolean;
  onReset: (password: string) => void;
}

function UserActions({ name, hasTwoStep, onReset }: UserActionsProps) {
  const params = { path: { name } };
  const resetPassword = async () => {
    const answer = await unwrap(api.POST("/api/admin/users/{name}/password", { params }));
    onReset(answer.password);
  };
  const removeTwoStep = async () => {
    await api.DELETE("/api/admin/users/{name}/two-step", { params });
    toast(`${name} sets up a new app at the next sign-in`);
    await refresh("admin");
  };
  const remove = async () => {
    await api.DELETE("/api/users/{name}", { params });
    toast(`${name} removed`);
    await Promise.all([refresh("admin"), refresh("me")]);
  };
  return (
    <span className="row">
      <ConfirmButton
        label="Reset Password"
        title={`Reset ${name}'s password?`}
        text="They are signed out everywhere. You get a temporary password to pass on."
        confirm="Reset Password"
        action={resetPassword}
      />
      {hasTwoStep && (
        <ConfirmButton
          label="Reset Two-Step"
          title={`Remove ${name}'s second step?`}
          text="Only do this if you are sure that it is really them who lost their phone. They are signed out, and set up a new app at the next sign-in."
          confirm="Remove Second Step"
          action={removeTwoStep}
        />
      )}
      <ConfirmButton
        className="danger"
        label="Remove"
        title={`Remove ${name}?`}
        text="Their account is deleted. Any tenant only they owned becomes yours."
        confirm="Remove User"
        typed={name}
        action={remove}
      />
    </span>
  );
}
