/** Signing in, staying signed in, and risky changes, against a pretend server. */

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Schemas } from "../api/client";
import { forgetKeys, signedIn, takeKeys } from "../session/keys";
import { config, fakeServer, keys, open, Refusal } from "./server";

const button = (name: string | RegExp) => screen.findByRole("button", { name });
const step = (more: Partial<Schemas["SignInStep"]>): Schemas["SignInStep"] => ({
  step: "code",
  ticket: "t1",
  secret: "",
  address: "",
  suggestion: "",
  account: "",
  ...more,
});
const security: Schemas["Security"] = {
  has_password: true,
  two_step_since: 1_700_000_000,
  recovery_left: 10,
  connected: [],
  sessions: [],
  tokens: [],
  events: [],
};

async function typePassword() {
  await userEvent.type(await screen.findByLabelText("Username"), " olga ");
  await userEvent.type(screen.getByLabelText("Password"), "a-long-password");
  await userEvent.click(await button("Sign In"));
}

describe("signing in", () => {
  beforeEach(forgetKeys);

  it("takes a password and a code, then opens the page that was asked for", async () => {
    const replies: Record<string, unknown> = {
      "POST /api/login": new Refusal(401, "Wrong username or password."),
      "GET /api/deployments": [],
    };
    fakeServer(replies);
    open("/deployments");
    await typePassword();
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password.");

    replies["POST /api/login"] = step({});
    replies["POST /api/login/code"] = { user: "olga", keys: keys("a1"), recovery_codes: [] };
    const calls = fakeServer(replies);
    await userEvent.click(await button("Sign In"));
    await userEvent.type(await screen.findByLabelText("Code"), "123456");
    expect(await screen.findByRole("heading", { name: "Deployments" })).toBeVisible();
    const code = calls.filter((call) => call.path === "/api/login/code");
    expect(code.map((call) => call.body)).toEqual([{ ticket: "t1", code: "123456" }]);
    expect(calls.find((call) => call.path === "/api/me")?.key).toBe("Bearer a1");
  });

  it("sets up an app the first time and shows recovery codes before going on", async () => {
    const calls = fakeServer({
      "GET /api/invites/abc": { tenant: "Bakery", role: "reader", by: "olga" },
      "POST /api/signup": step({ step: "setup", secret: "ABCDEFGH", address: "otpauth://x" }),
      "POST /api/login/code": { user: "rita", keys: keys("a1"), recovery_codes: ["aaaaa-bbbbb"] },
      "GET /api/apps": [],
    });
    open("/invite/abc");
    expect(await screen.findByRole("heading", { name: "Join Bakery" })).toBeVisible();
    expect(screen.queryByLabelText(/Tenant Name/)).toBeNull();
    await userEvent.type(screen.getByLabelText(/Username/), "rita");
    await userEvent.type(screen.getByLabelText(/Password/), "a-long-password");
    await userEvent.click(await button("Create Account"));
    expect(calls.find((call) => call.path === "/api/signup")?.body).toMatchObject({
      user: "rita",
      invite: "abc",
    });
    expect(await screen.findByTitle("Code for your authenticator app")).toBeInTheDocument();
    expect(screen.getByText("ABCD EFGH")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Code"), "123456");
    expect(await screen.findByLabelText("Recovery codes")).toHaveTextContent("aaaaa-bbbbb");
    expect(signedIn.get()).toBe(false);
    await userEvent.click(await button("I Have Saved Them"));
    expect(await screen.findByText("The whole cake is yours")).toBeVisible();
  });

  it("offers GitHub and Google where the server has them", async () => {
    fakeServer({ "GET /api/config": { ...config, providers: ["github"] } });
    open("/apps");
    expect(await button("Continue with GitHub")).toBeVisible();
    expect(screen.queryByRole("button", { name: /Google/ })).toBeNull();
  });

  it("goes on where it was after GitHub", async () => {
    sessionStorage.setItem("ch.place", "/invite/abc");
    const calls = fakeServer({
      "GET /api/invites/abc": { tenant: "Bakery", role: "reader", by: "olga" },
      "POST /api/oauth/finish": step({
        step: "signup",
        suggestion: "rita",
        account: "GitHub as Rita",
      }),
      "POST /api/signup": step({ step: "setup", secret: "A", address: "otpauth://x" }),
    });
    open("/connected");
    expect(await screen.findByRole("heading", { name: "Join Bakery" })).toBeVisible();
    expect(screen.getByLabelText(/Username/)).toHaveValue("rita");
    await userEvent.click(await button("Create Account"));
    const body = calls.find((call) => call.path === "/api/signup")?.body;
    expect(body).toMatchObject({ user: "rita", invite: "abc", ticket: "t1", password: "" });
  });

  it("explains when GitHub did not work", async () => {
    fakeServer({ "POST /api/oauth/finish": new Refusal(400, "This sign-in has expired.") });
    open("/connected");
    expect(await screen.findByText("This sign-in has expired.")).toBeVisible();
    expect(await screen.findByRole("heading", { name: "Sign In" })).toBeVisible();
  });
});

describe("staying signed in", () => {
  it("renews its key once before it runs out, whoever asks", async () => {
    takeKeys({ access: "old", renewal: "r1", seconds: 0 });
    const calls = fakeServer({
      "POST /api/session/renew": keys("new"),
      "GET /api/apps": [],
    });
    open("/apps");
    expect(await screen.findByText("The whole cake is yours")).toBeVisible();
    const renewals = calls.filter((call) => call.path === "/api/session/renew");
    expect(renewals.map((call) => call.body)).toEqual([{ renewal: "r1" }]);
    expect(new Set(calls.filter((c) => c.path === "/api/me").map((c) => c.key))).toEqual(
      new Set(["Bearer new"]),
    );
    expect(localStorage.getItem("ch.renewal")).toBe("new-next");
  });

  it("keeps nothing in storage when the server uses a cookie", () => {
    takeKeys({ access: "a", renewal: "", seconds: 600 });
    expect(localStorage.getItem("ch.renewal")).toBeNull();
    expect(JSON.stringify({ ...localStorage })).not.toContain('"a"');
  });

  it("finds out at the start whether someone is signed in", async () => {
    signedIn.set(null);
    let answer: unknown = new Refusal(502, "Down");
    fakeServer({ "POST /api/session/renew": () => answer, "GET /api/apps": [] });
    open("/apps");
    const again = await screen.findByRole("button", { name: "Try Again" }, { timeout: 4000 });
    answer = keys("a1");
    await userEvent.click(again);
    expect(await screen.findByText("The whole cake is yours")).toBeVisible();
  });

  it("asks to sign in again when the session has ended", async () => {
    fakeServer({ "GET /api/me": new Refusal(401, "Not logged in") });
    open("/apps");
    expect(await screen.findByRole("heading", { name: "Sign In" })).toBeVisible();
    expect(localStorage.getItem("ch.renewal")).toBeNull();
  });
});

describe("risky changes", () => {
  it("asks for a code and then does what was asked", async () => {
    let isConfirmed = false;
    const calls = fakeServer({
      "GET /api/security": security,
      "POST /api/session/confirm": () => {
        isConfirmed = true;
        return { ok: true };
      },
      "POST /api/token": () =>
        isConfirmed ? { token: "chk_secret" } : new Refusal(403, "Confirm", true),
    });
    open("/account");
    await userEvent.type(await screen.findByLabelText(/^Name/), "ci");
    await userEvent.click(await button("Create Token"));
    const dialog = await screen.findByRole("dialog", { name: "Confirm that it is you" });
    await userEvent.type(within(dialog).getByLabelText("Code"), "123456");
    expect(await screen.findByText("chk_secret")).toBeVisible();
    const sent = calls.filter((call) => call.path === "/api/token").map((call) => call.body);
    expect(sent).toHaveLength(2);
    expect(sent[1]).toEqual({ name: "ci", tenant: "bakery", rights: "deploy", days: 90 });
  });

  it("changes nothing when someone cancels", async () => {
    const calls = fakeServer({
      "GET /api/security": security,
      "POST /api/two-step/start": new Refusal(403, "Confirm", true),
    });
    open("/account");
    await userEvent.click(await button("Change App"));
    const dialog = await screen.findByRole("dialog", { name: "Confirm that it is you" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(await screen.findByText("Nothing was changed.")).toBeVisible();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.filter((call) => call.path === "/api/two-step/start")).toHaveLength(1);
  });

  it("stays open when the code is wrong", async () => {
    fakeServer({
      "GET /api/security": security,
      "POST /api/two-step/start": new Refusal(403, "Confirm", true),
      "POST /api/session/confirm": new Refusal(403, "That code is not right."),
    });
    open("/account");
    await userEvent.click(await button("Change App"));
    const dialog = await screen.findByRole("dialog", { name: "Confirm that it is you" });
    await userEvent.type(within(dialog).getByLabelText("Code"), "123456");
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("not right");
  });
});

vi.stubGlobal("scrollTo", () => undefined);
