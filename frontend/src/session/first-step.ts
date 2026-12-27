/** What survives the trip to GitHub or Google and back. */

import type { Schemas } from "../api/client";
import { createStore } from "../lib/store";

const PLACE = "ch.place";

/** The answer to the first step, for the sign-in page to go on with. */
export const firstStep = createStore<Schemas["SignInStep"] | null>(null);

export function rememberPlace(): void {
  sessionStorage.setItem(PLACE, window.location.hash.slice(1) || "/apps");
}

export function takePlace(): string {
  const place = sessionStorage.getItem(PLACE);
  sessionStorage.removeItem(PLACE);
  return place?.startsWith("/") ? place : "/apps";
}
