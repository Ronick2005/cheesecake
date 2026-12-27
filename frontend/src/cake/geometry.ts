/** Shapes and counts for the shelf, and for the flat slabs. */

import type { SlabLook } from "./look";

export const HEIGHT = 100;
const CRUST = 10;
const MIN_COLUMNS = 8;
const MAX_COLUMNS = 12;

export interface Stripe {
  top: number;
  height: number;
  className: string;
}

/** From the newest at the top to the crust at the bottom, in shares of the height. */
export function stripes({ layers, isBusy }: SlabLook): Stripe[] {
  const each = (HEIGHT - CRUST) / layers.length;
  const cake = layers.map((kind, i) => ({
    top: i * each,
    height: each,
    className: isBusy && kind === "live" ? "live busy" : kind,
  }));
  return [...cake, { top: HEIGHT - CRUST, height: CRUST, className: "crust" }];
}

/** The apps, and then free places. A few are always shown, and never more than fit side by side. */
export function columns<T>(items: T[], capacity: number): (T | undefined)[] {
  const wanted = Math.min(Math.max(capacity, MIN_COLUMNS), MAX_COLUMNS);
  const free = Math.max(Math.min(wanted, Math.max(capacity, items.length)) - items.length, 0);
  return [...items, ...Array.from({ length: free }, () => undefined)];
}

const ROW = 56;
const WIDTH = 160;
const FAR = 0.88; // how much of its height the slab keeps at the far side

/** The outline of one layer in a slab that is seen at an angle: straight in front, to the right. */
export function layerOutline(index: number, count: number, height = ROW): string {
  const middle = (count * ROW) / 2;
  const far = (y: number) => middle + (index * ROW + y - middle) * FAR - index * ROW;
  const [top, bottom] = [1, height - 1];
  return `M0 ${far(top).toFixed(1)}L${WIDTH} ${top}V${bottom}L0 ${far(bottom).toFixed(1)}Z`;
}
