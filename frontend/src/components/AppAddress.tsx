import type { Schemas } from "../api/client";
import { useSession } from "../session/context";
import { OutLink } from "./OutLink";

type Reachable = Pick<Schemas["App"], "url" | "port">;

/** Where to open an app, or null for apps that this visitor cannot reach. */
export function useAppUrl(app: Reachable | null): string | null {
  const { config } = useSession();
  if (!app) return null;
  if (app.url) return app.url;
  const isAway = !!config.portal && window.location.origin === config.portal;
  return isAway ? null : `http://${window.location.hostname}:${app.port}`;
}

export function AppAddress({ app }: { app: Reachable }) {
  const url = useAppUrl(app);
  if (!url) return <span className="soft">Home network only, port {app.port}</span>;
  return <OutLink href={url}>{url.replace(/^https?:\/\//, "")}</OutLink>;
}
