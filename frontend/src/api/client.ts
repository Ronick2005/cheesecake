import createClient from "openapi-fetch";
import { sessionToken, signOut, tenantSlug } from "../session/token";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type App = Schemas["App"];
export type AppDetail = Schemas["AppDetail"];
export type Version = Schemas["Version"];
export type Role = Schemas["Member"]["role"];

export class ApiError extends Error {}

const OFFLINE = "The server is not answering. Check that it is on and that you are connected.";

/** Headers for the few requests that do not go through the client below: uploads and logs. */
export function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const token = sessionToken.get();
  const tenant = tenantSlug.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (tenant) headers["X-Tenant"] = tenant;
  return headers;
}

export async function errorFrom(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  const isMessage = typeof body === "object" && body !== null && "error" in body;
  return new ApiError(isMessage ? String(body.error) : `The server returned ${response.status}.`);
}

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => fetch(request),
});

api.use({
  onRequest({ request }) {
    for (const [name, value] of Object.entries(authHeaders())) request.headers.set(name, value);
    return request;
  },
  async onResponse({ request, response }) {
    if (response.ok) return;
    const isLogin = new URL(request.url).pathname === "/api/login";
    if (response.status === 401 && sessionToken.get() && !isLogin) {
      signOut();
      throw new ApiError("Your session has ended. Sign in again.");
    }
    throw await errorFrom(response);
  },
  onError: () => new ApiError(OFFLINE),
});

/** Refused requests throw above, so what is left has data. */
export async function unwrap<T>(answer: Promise<{ data?: T }>): Promise<T> {
  return (await answer).data as T;
}
