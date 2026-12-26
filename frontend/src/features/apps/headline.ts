import type { App } from "../../api/client";

type Named = Pick<App, "name" | "status">;

const nameOrCount = (apps: Named[]) =>
  apps.length === 1 && apps[0] ? apps[0].name : `${apps.length} apps`;

/** One sentence about all apps, most urgent first. */
export function headline(apps: Named[]): string {
  const having = (...states: string[]) => apps.filter((app) => states.includes(app.status));
  const crashing = having("crashing");
  const busy = having("deploying", "updating");
  const running = having("running");
  const only = apps.length === 1 ? apps[0] : undefined;
  if (!apps.length) return "The whole cake is yours";
  if (crashing.length) {
    return `${nameOrCount(crashing)} ${crashing.length === 1 ? "keeps" : "keep"} crashing`;
  }
  if (busy.length) return `Deploying ${nameOrCount(busy)}`;
  if (only) return `${only.name} is ${only.status}`;
  if (running.length === apps.length) return `All ${apps.length} apps are running`;
  return `${running.length} of ${apps.length} apps are running`;
}
