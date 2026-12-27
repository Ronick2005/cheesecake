/** What a shelf has to be able to do, whether it is drawn in three dimensions or by the stylesheet. */

import type { SlabLook } from "./look";

export interface Layout {
  /** In pixels from the left end of the shelf. */
  places: { look: SlabLook; x: number }[];
  width: number;
  height: number;
  /** Room for the names above the slabs. */
  top: number;
}

export interface View {
  /** Where our eye is, from the left end of the shelf. */
  eye: number;
  /** How far the shelf is scrolled. */
  scroll: number;
  /** Per place: how far it is pulled out, 0 to 1. */
  open: number[];
  /** 0 to 1, for what is being deployed. */
  glow: number;
}

export interface ShelfView {
  arrange: (layout: Layout) => void;
  draw: (view: View) => void;
  /** The place at a point of the picture, or -1. */
  pick: (x: number, y: number) => number;
  dispose: () => void;
}

/** The stylesheet has the perspective. It only needs to know where we look from. */
export function flatShelf(floor: HTMLElement): ShelfView {
  let places: Layout["places"] = [];
  return {
    arrange(layout) {
      ({ places } = layout);
    },
    draw({ eye, open }) {
      floor.style.setProperty("--eye", `${(eye - floor.offsetLeft).toFixed(1)}px`);
      floor.querySelectorAll<HTMLElement>(".slab").forEach((slab, i) => {
        const now = open[i] ?? 0;
        const side = Math.max(-1, Math.min(1, (eye - (places[i]?.x ?? 0)) / 80));
        slab.style.setProperty("--open", now.toFixed(3));
        slab.style.setProperty("--turn", (now * side).toFixed(3));
      });
    },
    pick: () => -1,
    dispose: () => undefined,
  };
}
