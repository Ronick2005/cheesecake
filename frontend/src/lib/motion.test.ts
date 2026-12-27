import { afterEach, expect, it, vi } from "vitest";
import { animate, approach } from "./motion";

afterEach(() => vi.unstubAllGlobals());

/** Runs a second of a screen with this many frames, and counts how often we draw. */
function drawsPerSecond(hertz: number): number {
  let next: FrameRequestCallback | undefined;
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
    next = callback;
    return 1;
  });
  let draws = 0;
  animate(() => ++draws > 0);
  for (let frame = 0; frame < hertz; frame++) next?.((frame * 1000) / hertz);
  return draws;
}

it.each([30, 60, 75, 90, 120, 144, 165, 240, 360])("stays within 60 on a %i Hz screen", (hertz) => {
  expect(drawsPerSecond(hertz)).toBeLessThanOrEqual(60);
});

it("uses every frame of a 60 Hz screen", () => {
  expect(drawsPerSecond(60)).toBe(60);
  expect(drawsPerSecond(120)).toBe(60);
});

it("ends when there is nothing left to draw", () => {
  const request = vi.fn((callback: FrameRequestCallback) => {
    if (request.mock.calls.length < 10) callback(request.mock.calls.length * 17);
    return 1;
  });
  vi.stubGlobal("requestAnimationFrame", request);
  let left = 3;
  animate(() => --left > 0);
  expect(left).toBe(0);
  expect(request).toHaveBeenCalledTimes(3);
});

it("moves equally far in the same time, whatever the frame length", () => {
  const once = approach(0, 1, 8, 0.032);
  const twice = approach(approach(0, 1, 8, 0.016), 1, 8, 0.016);
  expect(twice).toBeCloseTo(once);
});
