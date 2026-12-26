import { expect, it } from "vitest";
import { HEIGHT, layOut, stripes } from "./geometry";

it("puts the first apps in front, next to each other", () => {
  const slots = layOut(["a", "b", "c"], 10);
  expect(slots).toHaveLength(10);
  const middles = slots.slice(0, 3).map((slot) => slot.middle);
  expect(middles[0]).toBeCloseTo(Math.PI / 2);
  expect((middles[1] ?? 0) + (middles[2] ?? 0)).toBeCloseTo(Math.PI);
});

it("shows kept versions newest first, without failed ones", () => {
  const recent = [
    { id: 1, status: "ok" },
    { id: 2, status: "failed" },
    { id: 3, status: "live" },
  ];
  const layers = stripes(recent);
  expect(layers.map((l) => l.className)).toEqual(["icing", "sponge live", "sponge alt", "crust"]);
  expect(layers.at(-1)?.bottom).toBe(HEIGHT);
});
