import { storage } from "../lib/storage";
import { createStore } from "../lib/store";

/** The tenant someone looks at, also after a reload. The session provider checks that it exists. */
export const tenantSlug = createStore(storage.get("ch.tenant"));
tenantSlug.subscribe(() => storage.set("ch.tenant", tenantSlug.get()));
