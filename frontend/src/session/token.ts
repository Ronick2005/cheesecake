import { storage } from "../lib/storage";
import { createStore, type Store } from "../lib/store";

/** A store that survives reloading the page. */
function remembered(key: string): Store<string | null> {
  const store = createStore(storage.get(key));
  store.subscribe(() => storage.set(key, store.get()));
  return store;
}

/**
 * The login is kept in localStorage and sent as a header, not as a cookie. Browsers send cookies to
 * every port of a host, so on the home network each deployed app would receive them.
 */
export const sessionToken = remembered("ch.token");

/** The tenant someone looks at. The session provider checks that it still exists. */
export const tenantSlug = remembered("ch.tenant");

export function signOut(): void {
  const token = sessionToken.get();
  if (!token) return;
  const headers = { Authorization: `Bearer ${token}` };
  fetch("/api/logout", { method: "POST", headers }).catch(() => undefined);
  sessionToken.set(null);
  tenantSlug.set(null);
}
