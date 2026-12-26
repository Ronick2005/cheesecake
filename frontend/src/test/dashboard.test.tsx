/** The dashboard as people use it, against a pretend server. */

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { sessionToken, tenantSlug } from "../session/token";
import { app, fakeServer, me, open, Refusal } from "./server";

const button = (name: string | RegExp) => screen.findByRole("button", { name });

describe("signing in", () => {
  it("shows why it did not work, then opens the page that was asked for", async () => {
    sessionToken.set(null);
    const replies: Record<string, unknown> = {
      "POST /api/login": new Refusal(401, "Wrong username or password."),
      "GET /api/deployments": [],
    };
    const calls = fakeServer(replies);
    open("/deployments");
    await userEvent.type(await screen.findByLabelText("Username"), " olga ");
    await userEvent.type(screen.getByLabelText("Password"), "a-long-password");
    await userEvent.click(await button("Sign in"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password.");

    calls.length = 0;
    fakeServer({ ...replies, "POST /api/login": { token: "new", user: "olga", admin: false } });
    await userEvent.click(await button("Sign in"));
    expect(await screen.findByRole("heading", { name: "Deployments" })).toBeVisible();
    expect(sessionToken.get()).toBe("new");
  });

  it("joins a tenant with an invite", async () => {
    sessionToken.set(null);
    const calls = fakeServer({
      "GET /api/invites/abc": { tenant: "Bakery", role: "reader", by: "olga" },
      "POST /api/signup": { token: "new", user: "rita", admin: false },
      "GET /api/apps": [],
    });
    open("/invite/abc");
    expect(await screen.findByRole("heading", { name: "Join Bakery" })).toBeVisible();
    expect(screen.queryByLabelText(/Tenant name/)).toBeNull();
    await userEvent.type(screen.getByLabelText(/Username/), "rita");
    await userEvent.type(screen.getByLabelText(/Password/), "a-long-password");
    await userEvent.click(await button("Create account"));
    expect(await screen.findByText("The whole cake is yours")).toBeVisible();
    const signup = calls.find((call) => call.path === "/api/signup");
    expect(signup?.body).toMatchObject({ user: "rita", invite: "abc" });
  });

  it("asks to sign in again when the session has ended", async () => {
    fakeServer({ "GET /api/me": new Refusal(401, "Not logged in") });
    open("/apps");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeVisible();
    expect(sessionToken.get()).toBeNull();
  });
});

describe("tenants", () => {
  it("names the tenant on screen in every request", async () => {
    tenantSlug.set("gone");
    const calls = fakeServer({ "GET /api/apps": [app] });
    open("/apps");
    expect(await screen.findByRole("heading", { name: "shop is running" })).toBeVisible();
    await userEvent.selectOptions(screen.getByLabelText("Tenant"), "Café");
    await waitFor(() =>
      expect(calls.filter((c) => c.path === "/api/apps").map((c) => c.tenant)).toEqual([
        "bakery",
        "cafe",
      ]),
    );
  });

  it("hides changes from readers", async () => {
    tenantSlug.set("cafe");
    fakeServer({
      "GET /api/apps/shop": { ...app, tenant: "cafe", role: "reader" },
      "GET /api/apps/shop/env": { SECRET: null },
    });
    open("/apps/shop/settings");
    expect(await screen.findByLabelText("Value of SECRET")).toHaveAttribute("readonly");
    for (const name of ["Restart", "Save and restart", "Delete app", "Change port"]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
  });

  it("lets a new person start with a tenant", async () => {
    fakeServer({ "GET /api/me": { ...me, tenants: [] } });
    open("/apps");
    expect(await screen.findByRole("heading", { name: "Create a tenant" })).toBeVisible();
  });
});

describe("an app", () => {
  const version = {
    app: "shop", user: "olga", created: 1_700_000_000, note: "", source: "terminal",
    kind: "static site", seconds: 5, size: 2048, commit_sha: "",
  }; // prettier-ignore
  const history = [
    { ...version, id: 2, status: "live", note: "Second" },
    { ...version, id: 1, status: "ok", note: "First" },
  ];
  const base = {
    "GET /api/apps/shop": app,
    "GET /api/apps/shop/history": history,
    "GET /api/apps/shop/deployments/2/changes": { known: false },
    "GET /api/apps/shop/deployments/1/changes": {
      known: true, since: null, files: 3, counts: null, added: [], changed: [], removed: [],
    }, // prettier-ignore
  };

  it("goes back to an older version", async () => {
    const reply = { deployment: 1, notes: ["Warning: slow"] };
    const calls = fakeServer({ ...base, "POST /api/apps/shop/rollback": reply });
    open("/apps/shop");
    await userEvent.click(await button(/First/));
    expect(await screen.findByText("The first recorded version, with 3 files.")).toBeVisible();
    await userEvent.click(await button("Go back to this"));
    expect(await screen.findByRole("status")).toHaveTextContent("Version 1 is live Warning: slow");
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({ id: 1 });
  });

  it("follows a deployment until it fails", async () => {
    let status = "building";
    fakeServer({
      ...base,
      "GET /api/apps/shop": () => ({
        ...app,
        status: status === "building" ? "deploying" : "running",
        baking: status === "building" ? { id: 3, stage: "build", progress: 0.5 } : null,
      }),
      "GET /api/apps/shop/deployments/3": () => ({
        status,
        log: "Starting...\nFailed: it crashed",
        stage: "start",
        progress: 1,
      }),
    });
    open("/apps/shop");
    expect(await screen.findByRole("heading", { name: "Deploying version 3" })).toBeVisible();
    await waitFor(() => expect(screen.getByText("Start")).toHaveAttribute("aria-current", "step"));
    status = "failed";
    const alert = await screen.findByRole("alert", {}, { timeout: 4000 });
    expect(alert).toHaveTextContent("Version 3 did not go live");
    expect(alert).toHaveTextContent("Failed: it crashed");
  });

  it("asks for the name before deleting", async () => {
    const calls = fakeServer({
      ...base,
      "GET /api/apps/shop/env": {},
      "DELETE /api/apps/shop": { ok: true },
      "GET /api/apps": [],
    });
    open("/apps/shop/settings");
    await userEvent.click(await button("Delete app"));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByRole("button", { name: "Delete app" })).toBeDisabled();
    await userEvent.type(dialog.getByLabelText("Type shop to confirm"), "shop");
    await userEvent.click(dialog.getByRole("button", { name: "Delete app" }));
    expect(await screen.findByText("The whole cake is yours")).toBeVisible();
    expect(calls.some((call) => call.method === "DELETE")).toBe(true);
  });

  it("shows a refusal and keeps what was typed", async () => {
    const calls = fakeServer({
      ...base,
      "GET /api/apps/shop/env": { A: "1" },
      "POST /api/apps/shop/env": new Refusal(409, "'shop' is already being changed."),
    });
    open("/apps/shop/settings");
    const input = await screen.findByLabelText("Value of A");
    await userEvent.clear(input);
    await userEvent.type(input, "two");
    await userEvent.click(await button("Save and restart"));
    expect(await screen.findByRole("alert")).toHaveTextContent("already being changed");
    expect(screen.getByLabelText("Value of A")).toHaveValue("two");
    expect(calls.at(-1)?.body).toEqual({ set: { A: "two" }, unset: [] });
  });
});

it("jumps to a page from the keyboard", async () => {
  fakeServer({ "GET /api/apps": [app], "GET /api/tenants/bakery/activity": [] });
  const router = open("/activity");
  await screen.findByRole("heading", { name: "Activity" });
  await userEvent.keyboard("{Control>}k{/Control}");
  await userEvent.type(screen.getByRole("combobox", { name: /Search/ }), "logs shop");
  await screen.findByText("Logs of shop");
  await userEvent.keyboard("{Enter}");
  await waitFor(() => expect(router.state.location.pathname).toBe("/apps/shop/logs"));
});

it("connects several branches of a repository", async () => {
  const calls = fakeServer({
    "POST /api/repos/check": {
      repo: "acme/shop", needs_key: false, private: false, default: "main",
      branches: ["main", "dev"], public_key: null, add_url: null,
    }, // prettier-ignore
    "POST /api/repos/deploy": { apps: ["shop", "shop-dev"] },
    "GET /api/apps": [app],
  });
  open("/new");
  await userEvent.type(await screen.findByLabelText("Repository"), "acme/shop");
  await userEvent.click(await button("Find branches"));
  await userEvent.click(await screen.findByRole("checkbox", { name: "dev" }));
  await userEvent.type(screen.getByLabelText(/Environment variables/), "A=1");
  await userEvent.click(await button("Deploy"));
  await screen.findByRole("heading", { name: "shop is running" });
  expect(calls.find((call) => call.path === "/api/repos/deploy")?.body).toMatchObject({
    branches: [
      { branch: "main", name: "shop" },
      { branch: "dev", name: "shop-dev" },
    ],
    env: { A: "1" },
  });
});
