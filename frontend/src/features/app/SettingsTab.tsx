import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { api, unwrap, type AppDetail } from "../../api/client";
import { envQuery, queryClient, refresh } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { AppAddress } from "../../components/AppAddress";
import { ConfirmButton } from "../../components/ConfirmButton";
import { QueryState } from "../../components/QueryState";
import { useAction } from "../../lib/hooks";
import { toast } from "../../lib/toast";
import { useSession } from "../../session/context";
import { useApp } from "./app-context";
import { EnvEditor } from "./EnvEditor";

export function SettingsTab() {
  const app = useApp();
  const { canEdit, config } = useSession();
  const env = useQuery(envQuery(app.name));
  return (
    <>
      <section className="block">
        <h2>Environment variables</h2>
        <p className="soft">
          Passwords, keys and options your app reads when it starts. Saving restarts the app. Names
          that start with NEXT_PUBLIC_, VITE_, REACT_APP_ or PUBLIC_ are built into the pages, so
          deploy again after changing those.
        </p>
        <QueryState query={env}>
          {(data) => <EnvEditor key={env.dataUpdatedAt} app={app.name} env={data} />}
        </QueryState>
      </section>
      {config.domain && app.deployment && <PublicAddress app={app} canEdit={canEdit} />}
      {app.deployment && <ContainerPort key={app.inner_port} app={app} canEdit={canEdit} />}
      {canEdit && <DeleteApp name={app.name} />}
    </>
  );
}

interface SectionProps {
  app: AppDetail;
  canEdit: boolean;
}

function PublicAddress({ app, canEdit }: SectionProps) {
  const toggle = async () => {
    const params = { path: { name: app.name } };
    const body = { public: !app.public };
    const { url } = await unwrap(api.POST("/api/apps/{name}/public", { params, body }));
    toast(url ? `${app.name} is public at ${url.slice(8)}` : `${app.name} is no longer public`);
    await refresh("app", app.name);
  };
  return (
    <section className="block">
      <h2>Public address</h2>
      <p className="soft">
        {app.url ? (
          <>
            Anyone on the internet can open this app at <AppAddress app={app} />.
          </>
        ) : (
          "This app can only be opened on your own network."
        )}
      </p>
      {canEdit && (
        <ActionButton
          className={app.url ? undefined : "main-action"}
          busy="Changing…"
          action={toggle}
        >
          {app.url ? "Turn off public address" : "Make public"}
        </ActionButton>
      )}
    </section>
  );
}

function ContainerPort({ app, canEdit }: SectionProps) {
  const [port, setPort] = useState(String(app.inner_port ?? ""));
  const { busy, run } = useAction();
  const save = async () => {
    const params = { path: { name: app.name } };
    const body = { port: Number(port) };
    const { notes } = await unwrap(api.POST("/api/apps/{name}/port", { params, body }));
    toast([`Container port is now ${port}`, ...notes].join("\n"));
    await refresh("app", app.name);
  };
  return (
    <section className="block">
      <h2>Container port</h2>
      <p className="soft">
        The port your app listens on inside its container. The app's address does not change.
      </p>
      <form
        className="row"
        onSubmit={(event) => {
          event.preventDefault();
          void run(save);
        }}
      >
        <label className="row">
          Port
          <input
            type="number"
            min={1}
            max={65535}
            required
            readOnly={!canEdit}
            value={port}
            onChange={(e) => setPort(e.target.value)}
          />
        </label>
        {canEdit && (
          <button className="main-action" type="submit" disabled={busy}>
            {busy ? "Changing…" : "Change port"}
          </button>
        )}
      </form>
    </section>
  );
}

function DeleteApp({ name }: { name: string }) {
  const navigate = useNavigate();
  const remove = async () => {
    await api.DELETE("/api/apps/{name}", { params: { path: { name } } });
    toast(`${name} deleted`);
    await navigate("/apps");
    queryClient.removeQueries({ queryKey: ["app", name] });
  };
  return (
    <section className="block">
      <h2>Delete app</h2>
      <p className="soft">
        Removes the app, every version and everything it stored in /data. This cannot be undone.
      </p>
      <ConfirmButton
        className="danger"
        label="Delete app"
        title={`Delete ${name}?`}
        text="Its versions and stored data are removed for good."
        confirm="Delete app"
        typed={name}
        action={remove}
      />
    </section>
  );
}
