import createClient from "openapi-fetch";
import { askForCode } from "../session/confirm";
import { accessKey, forgetKeys, signedIn } from "../session/keys";
import { tenantSlug } from "../session/tenant";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type App = Schemas["App"];
export type AppDetail = Schemas["AppDetail"];
export type Version = Schemas["Version"];
export type Role = Schemas["Member"]["role"];

export class ApiError extends Error {}

const OFFLINE = "The server is not answering. Check that it is on and that you are connected.";

/** Headers for the few requests that do not go through the client below: uploads and logs. */
export async function authHeaders(): Promise<Record<string, string>> {
  const headers: Record<string, string> = {};
  const token = await accessKey();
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

/** Risky changes need a fresh code. This asks for it and sends the request again. */
async function send(request: Request): Promise<Response> {
  const again = request.clone();
  const response = await fetch(request);
  if (response.status !== 403) return response;
  const answer = (await response
    .clone()
    .json()
    .catch(() => null)) as { needs_code?: boolean } | null;
  if (!answer?.needs_code) return response;
  await askForCode();
  for (const [name, value] of Object.entries(await authHeaders())) again.headers.set(name, value);
  return fetch(again);
}

export const api = createClient<paths>({ baseUrl: window.location.origin, fetch: send });

api.use({
  async onRequest({ request }) {
    const headers = Object.entries(await authHeaders());
    for (const [name, value] of headers) request.headers.set(name, value);
    return request;
  },
  async onResponse({ request, response }) {
    if (response.ok) return;
    if (response.status === 401 && signedIn.get() && request.headers.has("Authorization")) {
      forgetKeys();
      throw new ApiError("Your session has ended. Sign in again.");
    }
    throw await errorFrom(response);
  },
  // fetch throws a TypeError when it gets no answer. Other errors explain themselves.
  onError: ({ error }) =>
    error instanceof Error && !(error instanceof TypeError) ? error : new ApiError(OFFLINE),
});

/** Refused requests throw above, so what is left has data. */
export async function unwrap<T>(answer: Promise<{ data?: T }>): Promise<T> {
  return (await answer).data as T;
}
