/** Movement that is drawn at most 60 times a second, also on faster screens, and stops when done. */

const FRAME_MS = 1000 / 60;
const JITTER_MS = 1.5; // frames of a 60 Hz screen are never exactly equally long
const LONGEST_S = 0.05; // after a pause, go on instead of jumping

/**
 * Calls `draw` with the seconds that passed, until it returns false. Returns a function that stops
 * it early.
 */
export function animate(draw: (seconds: number) => boolean): () => void {
  let last: number | undefined;
  let id = 0;
  const tick = (now: number) => {
    const passed = last === undefined ? FRAME_MS : now - last;
    if (passed >= FRAME_MS - JITTER_MS) {
      last = now;
      if (!draw(Math.min(passed / 1000, LONGEST_S))) return;
    }
    id = requestAnimationFrame(tick);
  };
  id = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(id);
}

/** A step from a value towards a target. The rate says how eagerly, whatever the frame length. */
export const approach = (value: number, target: number, rate: number, seconds: number) =>
  value + (target - value) * (1 - Math.exp(-rate * seconds));

export const prefersStillness = () =>
  typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
