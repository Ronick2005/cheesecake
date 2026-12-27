import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";
import type { AppDetail, Schemas } from "../api/client";
import { queryClient } from "../api/queries";
import { Toasts } from "../components/Toasts";
import { routes } from "../router";
import { ConfirmCode } from "../session/ConfirmCode";

export const me: Schemas["Me"] = {
  user: "olga",
  admin: false,
  max_upload: 1000,
  tenants: [
    { slug: "bakery", name: "Bakery", status: "active", role: "owner" },
    { slug: "cafe", name: "Café", status: "active", role: "reader" },
  ],
};
export const config: Schemas["ServerConfig"] = {
  version: "2.0.0",
  signup: "approval",
  domain: "example.org",
  portal: "",
  max_apps: 10,
  package: "cheesecake-cli",
  package_server: "",
  providers: [],
};
export const app: AppDetail = {
  name: "shop",
  tenant: "bakery",
  owner: "olga",
  port: 9001,
  url: "https://shop.example.org",
  public: true,
  status: "running",
  deployment: 2,
  inner_port: 3000,
  note: "Second",
  by: "olga",
  at: 1_700_000_000,
  uptime: 1,
  recent: [
    { id: 1, status: "ok" },
    { id: 2, status: "live" },
  ],
  preview: null,
  source: null,
  baking: null,
  role: "owner",
};

type Reply = unknown;
interface Call {
  method: string;
  path: string;
  body: unknown;
  tenant: string | null;
  key: string | null;
}

/** An error the server would send. */
export class Refusal {
  constructor(
    readonly status: number,
    readonly error: string,
    readonly needsCode = false,
  ) {}
}

/** Answers requests from a table like { "GET /api/apps": [app] }. Records every call. */
export function fakeServer(replies: Record<string, Reply>): Call[] {
  const calls: Call[] = [];
  const all: Record<string, Reply> = { "GET /api/me": me, "GET /api/config": config, ...replies };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const request =
      input instanceof Request ? input : new Request(new URL(String(input), location.href), init);
    const path = new URL(request.url).pathname;
    const key = `${request.method} ${path}`;
    const text = await request.text();
    const tenant = request.headers.get("X-Tenant");
    const authorization = request.headers.get("Authorization");
    const body: unknown = text ? JSON.parse(text) : null;
    calls.push({ method: request.method, path, body, tenant, key: authorization });
    const known = key in all ? all[key] : new Refusal(404, `No reply for ${key}`);
    const reply: Reply = typeof known === "function" ? (known as () => Reply)() : known;
    if (reply instanceof Refusal)
      return Response.json(
        { error: reply.error, needs_code: reply.needsCode },
        { status: reply.status },
      );
    return Response.json(reply);
  });
  return calls;
}

export const keys = (access: string) => ({ access, renewal: `${access}-next`, seconds: 600 });

/** The whole dashboard at an address. */
export function open(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <ConfirmCode />
      <Toasts />
    </QueryClientProvider>,
  );
  return router;
}
