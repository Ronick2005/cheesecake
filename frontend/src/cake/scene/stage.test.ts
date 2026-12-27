import { expect, it } from "vitest";
import { createPace } from "./stage";

const run = (pace: ReturnType<typeof createPace>, ms: number, frames: number) =>
  Array.from({ length: frames }, (_, i) => pace.next(1e6 + i * ms)).filter((s) => s !== "fine");

it("keeps the picture sharp while the device keeps up", () => {
  const pace = createPace();
  expect(run(pace, 17, 500)).toEqual([]);
  expect(pace.ratio()).toBe(1);
});

it("draws fewer pixels on a slow device, but not endlessly fewer", () => {
  const pace = createPace();
  expect(run(pace, 40, 500)).toEqual(["less"]);
  expect(pace.ratio()).toBe(0.75);
});

it("gives up when even that is far too slow", () => {
  expect(run(createPace(), 200, 45)).toEqual(["less", "hopeless"]);
});

it("does not mistake pauses for slow frames", () => {
  expect(run(createPace(), 5000, 100)).toEqual([]);
});
