import { useState } from "react";
import { api, unwrap, type Schemas } from "../../api/client";
import { refresh } from "../../api/queries";
import { ActionForm } from "../../components/ActionForm";
import { Ago } from "../../components/Ago";
import { ConfirmButton } from "../../components/ConfirmButton";
import { SecretDialog } from "../../components/Copy";
import { Field } from "../../components/Field";
import { Table } from "../../components/Table";
import { useSession } from "../../session/context";

type Rights = Schemas["NewApiToken"]["rights"];
const RIGHTS: Record<Rights, string> = {
  read: "Read",
  deploy: "Read and deploy",
  manage: "Everything about apps",
};
const DAYS = [7, 30, 90, 365];

export function ApiTokens({ tokens }: { tokens: Schemas["ApiToken"][] }) {
  const { me } = useSession();
  return (
    <section className="block">
      <header>
        <h2>API Tokens</h2>
        <p className="soft">
          For scripts and CI. Each token works in one tenant only and never for account settings.
        </p>
      </header>
      <Table
        columns={["Token", "Rights", "Tenant", "Last Used", "Ends", ""]}
        empty="No tokens yet."
      >
        {tokens.map((token) => (
          <tr key={token.id}>
            <td>
              <strong>{token.name}</strong>
            </td>
            <td>{token.rights === "manage" ? "Manage" : RIGHTS[token.rights]}</td>
            <td>{token.tenant}</td>
            <td>{token.used ? <Ago at={token.used} /> : <span className="soft">Never</span>}</td>
            <td>{new Date(token.expires * 1000).toLocaleDateString()}</td>
            <td className="end">
              <DeleteToken token={token} />
            </td>
          </tr>
        ))}
      </Table>
      {me.tenants.length > 0 && <NewToken />}
    </section>
  );
}

function DeleteToken({ token }: { token: Schemas["ApiToken"] }) {
  const remove = async () => {
    await api.DELETE("/api/tokens/{token_id}", { params: { path: { token_id: token.id } } });
    await refresh("security");
  };
  return (
    <ConfirmButton
      className="danger"
      label="Delete"
      title={`Delete ${token.name}?`}
      text="Scripts that use it stop working at once."
      confirm="Delete Token"
      action={remove}
    />
  );
}

function NewToken() {
  const { me, tenant } = useSession();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState(
    me.tenants.some((t) => t.slug === tenant?.slug) ? tenant?.slug : me.tenants[0]?.slug,
  );
  const [rights, setRights] = useState<Rights>("deploy");
  const [days, setDays] = useState(90);
  const [created, setCreated] = useState<string | null>(null);
  const create = async () => {
    const body = { name, tenant: slug ?? "", rights, days };
    setCreated((await unwrap(api.POST("/api/token", { body }))).token);
    setName("");
    await refresh("security");
  };
  return (
    <ActionForm className="cell" action={create} submit="Create Token" busy="Creating…">
      <h3>New Token</h3>
      <div className="fields">
        <Field label="Name" hint="To recognize it later.">
          <input
            value={name}
            maxLength={60}
            required
            autoComplete="off"
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field label="Tenant">
          <select value={slug} onChange={(e) => setSlug(e.target.value)}>
            {me.tenants.map((t) => (
              <option key={t.slug} value={t.slug}>
                {t.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Rights">
          <select value={rights} onChange={(e) => setRights(e.target.value as Rights)}>
            {(Object.keys(RIGHTS) as Rights[]).map((r) => (
              <option key={r} value={r}>
                {RIGHTS[r]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Works For">
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {DAYS.map((d) => (
              <option key={d} value={d}>
                {d === 365 ? "One year" : `${d} days`}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {created && (
        <SecretDialog
          title="Your New Token"
          text="Use it as CH_TOKEN. It is shown only now."
          value={created}
          onClose={() => setCreated(null)}
        />
      )}
    </ActionForm>
  );
}
