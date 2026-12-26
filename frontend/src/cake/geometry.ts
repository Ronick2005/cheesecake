/** The maths of the cake: an ellipse seen from above and in front, cut into equal slices. */

import type { App } from "../api/client";

const CENTER = { x: 320, y: 128 };
const RADIUS = { x: 172, y: 88 };
export const HEIGHT = 74;
export const PLATE = { x: CENTER.x, y: CENTER.y + HEIGHT };

const ICING = 11;
const CRUST = 10;
const MIN_SLICES = 6;
const MAX_SLICES = 14;
const MAX_LAYERS = 6;

export type Point = [number, number];

/** The point at an angle and a share of the radius, z below the top of the cake. */
export const pointAt = (angle: number, share: number, z: number): Point => [
  CENTER.x + RADIUS.x * share * Math.cos(angle),
  CENTER.y + RADIUS.y * share * Math.sin(angle) + z,
];

export const toPath = (points: Point[]) =>
  `M${points.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}Z`;

export const spread = (from: number, to: number, steps: number) =>
  Array.from({ length: steps + 1 }, (_, i) => from + ((to - from) * i) / steps);

export interface Slot<T> {
  item: T | undefined;
  from: number;
  middle: number;
  to: number;
}

/** Fills from the front, left and right in turn, so a few apps stay together and visible. */
export function layOut<T>(items: T[], capacity: number): Slot<T>[] {
  const count = Math.min(Math.max(items.length, capacity, MIN_SLICES), MAX_SLICES);
  const step = (2 * Math.PI) / count;
  return Array.from({ length: count }, (_, i) => {
    const middle = Math.PI / 2 + (i % 2 ? 1 : -1) * Math.ceil(i / 2) * step;
    return { item: items[i], from: middle - step / 2, middle, to: middle + step / 2 };
  });
}

export interface Stripe {
  top: number;
  bottom: number;
  className: string;
}

/** What the side of a slice shows: icing, one stripe per kept version, and the crust. */
export function stripes(recent: App["recent"]): Stripe[] {
  const kept = recent
    .filter((v) => v.status !== "failed" && v.status !== "building")
    .slice(-MAX_LAYERS)
    .reverse();
  const count = Math.max(kept.length, 1);
  const each = (HEIGHT - ICING - CRUST) / count;
  const layers = Array.from({ length: count }, (_, i) => ({
    top: ICING + i * each,
    bottom: ICING + (i + 1) * each,
    className: kept[i]?.status === "live" ? "sponge live" : i % 2 ? "sponge alt" : "sponge",
  }));
  return [
    { top: 0, bottom: ICING, className: "icing" },
    ...layers,
    { top: HEIGHT - CRUST, bottom: HEIGHT, className: "crust" },
  ];
}
