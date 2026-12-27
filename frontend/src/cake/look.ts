/** What a slab is made of, for the pictures in three dimensions and for the flat ones. */

import type { App, Version } from "../api/client";

/** live, custard and cream are versions. The others say that something is different. */
export type Kind = "live" | "custard" | "cream" | "old" | "bad" | "ghost";

export interface SlabLook {
  /** From the newest at the top. Empty for a free place. */
  layers: Kind[];
  /** Being deployed right now. */
  isBusy: boolean;
}

const MAX_LAYERS = 6;
export const FREE: SlabLook = { layers: [], isBusy: false };

const sponge = (index: number): Kind => (index % 2 ? "cream" : "custard");

/** The versions of an app that can still be opened, as layers. */
export function slabOf(app: Pick<App, "recent" | "status">): SlabLook {
  const kept = app.recent
    .filter((v) => v.status !== "failed" && v.status !== "building")
    .slice(-MAX_LAYERS)
    .reverse();
  const isUp = ["running", "deploying", "updating", "crashing"].includes(app.status);
  const live: Kind = app.status === "crashing" ? "bad" : "live";
  const layers = kept.map((v, i): Kind => (!isUp ? "old" : v.status === "live" ? live : sponge(i)));
  return {
    layers: layers.length ? layers : ["old"],
    isBusy: app.status === "deploying" || app.status === "updating",
  };
}

/** One layer per version, also for those that failed or were cleaned up. */
export function layerOf(version: Pick<Version, "status">, index: number): Kind {
  if (version.status === "live") return "live";
  if (version.status === "failed") return "ghost";
  return version.status === "expired" ? "old" : sponge(index);
}
