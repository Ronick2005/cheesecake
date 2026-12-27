import { useState } from "react";
import { useNavigate } from "react-router";
import { api, unwrap } from "../../api/client";
import { refresh } from "../../api/queries";
import { ActionForm } from "../../components/ActionForm";
import { Field } from "../../components/Field";
import { Frame, PageHead } from "../../components/Frame";
import { useSession } from "../../session/context";
import { tenantSlug } from "../../session/tenant";

export function NewTenantPage() {
  const { me, config } = useSession();
  const [name, setName] = useState("");
  const navigate = useNavigate();
  const create = async () => {
    const { slug } = await unwrap(api.POST("/api/tenants", { body: { name } }));
    await refresh("me");
    tenantSlug.set(slug);
    void navigate("/apps");
  };
  return (
    <Frame title="New Tenant">
      <PageHead title="New Tenant" />
      <section className="block">
        <p className="soft">
          A tenant is a separate space with its own apps and members.
          {config.signup !== "open" &&
            !me.admin &&
            " A server admin approves it before it can deploy."}
        </p>
        <ActionForm className="cell" action={create} submit="Create Tenant" busy="Creating…">
          <Field label="Name" hint="Your team, company or project.">
            <input
              required
              minLength={2}
              maxLength={40}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
        </ActionForm>
      </section>
    </Frame>
  );
}
