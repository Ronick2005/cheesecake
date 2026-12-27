/**
 * The two keys of a signed-in browser.
 *
 * The access key is a JWT for the Authorization header. It lasts ten minutes and exists only in this
 * page's memory. The renewal key gets the next one and changes every time. At the public address it
 * is in a cookie that no script can read, so this file never sees it.
 *
 * On the home network all apps share the server's host name, and browsers send cookies to every port
 * of a host. Each app would receive the key. So there it is kept in localStorage, which belongs to
 * this port alone.
 */

import type { Schemas } from "../api/client";
import { storage } from "../lib/storage";
import { createStore } from "../lib/store";
import { tenantSlug } from "./tenant";

const RENEWAL = "ch.renewal";
const EARLY_MS = 30_000; // renew a little before it runs out

/** null until the server has said whether someone is signed in. */
export const signedIn = createStore<boolean | null>(null);

let access = "";
let until = 0;
let renewing: Promise<void> | null = null;

export function takeKeys(keys: Schemas["Keys"]): void {
  access = keys.access;
  until = Date.now() + keys.seconds * 1000 - EARLY_MS;
  storage.set(RENEWAL, keys.renewal || null);
  const isIn = !!keys.access;
  if (signedIn.get() !== isIn) signedIn.set(isIn);
}

export function forgetKeys(): void {
  tenantSlug.set(null);
  takeKeys({ access: "", renewal: "", seconds: 0 });
}

async function renew(): Promise<void> {
  const response = await fetch("/api/session/renew", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ renewal: storage.get(RENEWAL) ?? "" }),
  });
  if (response.status === 401) return forgetKeys();
  // The server is restarting, for example. Whoever was signed in still is.
  if (!response.ok) throw new Error(`The server returned ${response.status}.`);
  const keys = (await response.json()) as Schemas["Keys"];
  if (keys.access) takeKeys(keys);
  else forgetKeys();
}

/** Asks for new keys. Everyone who needs them at the same moment shares one request. */
export function renewKeys(): Promise<void> {
  renewing ??= renew().finally(() => (renewing = null));
  return renewing;
}

/** A key that still works, or "" for someone who is signed out. */
export async function accessKey(): Promise<string> {
  if (signedIn.get() && Date.now() >= until) await renewKeys();
  return access;
}

export async function signOut(): Promise<void> {
  const key = await accessKey().catch(() => "");
  const headers = { Authorization: `Bearer ${key}` };
  if (key) await fetch("/api/logout", { method: "POST", headers }).catch(() => undefined);
  forgetKeys();
}

storage.set("ch.token", null); // from before version 2.2
