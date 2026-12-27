import { useEffect, useRef, type PointerEvent } from "react";
import { animate, approach, prefersStillness } from "../lib/motion";
import type { SlabLook } from "./look";
import { useDrawing } from "./useDrawing";
import { flatShelf } from "./view";

const EYE_RATE = 5;
const OPEN_RATE = 12;
const LOOK = 0.45; // how far the view follows the pointer
const STILL = 0.002;
const GLOW_S = 2.2;

const load = () => import("./scene/shelf").then((module) => module.createShelf);

/** Where we stand in front of the shelf, and which slab is pulled out. Both glide into place. */
export function useShelf(looks: SlabLook[]) {
  const frame = useRef<HTMLDivElement>(null);
  const shelf = useRef<HTMLDivElement>(null);
  const wake = useRef<() => void>(() => undefined);
  const pick = useRef<(x: number, y: number) => number>(() => -1);
  const look = useRef(0); // the pointer, from -0.5 to 0.5
  const pulled = useRef(-1);
  const state = useRef<{ eye: number | null; open: number[] }>({ eye: null, open: [] });
  const { drawing, isFlat } = useDrawing(frame, load);
  const looksKey = JSON.stringify(looks);

  useEffect(() => {
    const element = shelf.current;
    const floor = element?.firstElementChild;
    if (!element || !(floor instanceof HTMLElement)) return;
    const view = isFlat ? flatShelf(floor) : drawing;
    if (!view) return;
    const slabs = JSON.parse(looksKey) as SlabLook[];
    const places = Array.from(floor.children) as HTMLElement[];
    const hasGlow = slabs.some((slab) => slab.isBusy);
    let stop: (() => void) | null = null;
    let time = 0;

    const arrange = () => {
      const top = places[0] ? parseFloat(getComputedStyle(places[0]).paddingTop) : 0;
      view.arrange({
        places: slabs.map((slab, i) => ({
          look: slab,
          x: floor.offsetLeft + (places[i]?.offsetLeft ?? 0),
        })),
        width: element.clientWidth,
        height: element.clientHeight,
        top,
      });
    };
    const draw = (seconds: number) => {
      const now = state.current;
      const isStill = prefersStillness();
      const target = element.scrollLeft + element.clientWidth * (0.5 + look.current * LOOK);
      now.eye ??= element.scrollLeft; // the first time, walk in from the left
      now.eye = isStill ? target : approach(now.eye, target, EYE_RATE, seconds);
      let isMoving = Math.abs(target - now.eye) > 0.3;
      if (!isMoving) now.eye = target;
      now.open = slabs.map((_, i) => {
        const goal = i === pulled.current ? 1 : 0;
        const next = isStill ? goal : approach(now.open[i] ?? 0, goal, OPEN_RATE, seconds);
        if (Math.abs(goal - next) < STILL) return goal;
        isMoving = true;
        return next;
      });
      if (hasGlow && !isStill) {
        time += seconds;
        isMoving = true;
      }
      const glow = 0.5 - 0.5 * Math.cos((time / GLOW_S) * 2 * Math.PI);
      view.draw({ eye: now.eye, scroll: element.scrollLeft, open: now.open, glow });
      if (!isMoving) stop = null;
      return isMoving;
    };
    const start = () => (stop ??= animate(draw));
    const onResize = () => {
      arrange();
      start();
    };
    wake.current = start;
    pick.current = view.pick;
    arrange();
    start();
    const sizes = typeof ResizeObserver === "function" ? new ResizeObserver(onResize) : null;
    sizes?.observe(element);
    element.addEventListener("scroll", start, { passive: true });
    return () => {
      stop?.();
      sizes?.disconnect();
      element.removeEventListener("scroll", start);
      wake.current = () => undefined;
      pick.current = () => -1;
    };
  }, [drawing, isFlat, looksKey]);

  /** The slab under the pointer. Its side can reach into the column of its neighbor. */
  const slabAt = (event: { clientX: number; clientY: number; target: EventTarget }) => {
    const element = shelf.current;
    if (!element) return -1;
    const box = element.getBoundingClientRect();
    const hit = pick.current(event.clientX - box.left, event.clientY - box.top);
    if (hit >= 0) return hit;
    const place = event.target instanceof Element ? event.target.closest(".place") : null;
    return place ? Array.from(place.parentElement?.children ?? []).indexOf(place) : -1;
  };
  const pull = (index: number) => {
    pulled.current = index;
    wake.current();
  };

  return {
    frame,
    shelf,
    isFlat,
    slabAt,
    pull,
    handlers: {
      onPointerMove: (event: PointerEvent<HTMLElement>) => {
        if (event.pointerType !== "mouse") return;
        const box = event.currentTarget.getBoundingClientRect();
        look.current = (event.clientX - box.left) / (box.width || 1) - 0.5;
        const index = slabAt(event);
        const isApp = !!looks[index]?.layers.length;
        event.currentTarget.style.cursor = isApp ? "pointer" : "";
        pull(isApp ? index : -1);
      },
      onPointerLeave: () => {
        look.current = 0;
        pull(-1);
      },
    },
  };
}
