import { api, unwrap, type Schemas } from "../../api/client";
import { rememberPlace } from "../../session/first-step";

export type Provider = Schemas["ServerConfig"]["providers"][number];
export const PROVIDERS: Record<Provider, string> = { github: "GitHub", google: "Google" };

/** Leaves this page. `connect` adds the account to the person who is signed in. */
export async function goTo(provider: Provider, connect: boolean): Promise<void> {
  const params = { path: { provider } };
  const answer = await unwrap(
    api.POST("/api/oauth/{provider}/start", { params, body: { connect } }),
  );
  rememberPlace();
  window.location.assign(answer.url);
}
