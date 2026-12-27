import { expect, it } from "vitest";
import { columns, HEIGHT, layerOutline, stripes } from "./geometry";
import { layerOf, slabOf } from "./look";

it("shows kept versions newest first, without failed ones", () => {
  const recent = [
    { id: 1, status: "ok" },
    { id: 2, status: "failed" },
    { id: 3, status: "live" },
  ];
  const layers = stripes(slabOf({ recent, status: "running" }));
  expect(layers.map((l) => l.className)).toEqual(["live", "cream", "crust"]);
  const last = layers.at(-1);
  expect((last?.top ?? 0) + (last?.height ?? 0)).toBe(HEIGHT);
});

it("shows in the slab how the app is", () => {
  const recent = [
    { id: 1, status: "ok" },
    { id: 2, status: "live" },
  ];
  expect(slabOf({ recent, status: "stopped" }).layers).toEqual(["old", "old"]);
  expect(slabOf({ recent, status: "crashing" }).layers).toEqual(["bad", "cream"]);
  expect(slabOf({ recent, status: "deploying" }).isBusy).toBe(true);
  expect(slabOf({ recent: [], status: "deploying" }).layers).toEqual(["old"]);
  expect(layerOf({ status: "failed" }, 0)).toBe("ghost");
});

it("fills up with free places, but never invents more than there are", () => {
  expect(columns(["a", "b"], 10)).toHaveLength(10);
  expect(columns(["a", "b"], 3)).toHaveLength(3);
  expect(columns(["a"], 50)).toHaveLength(12);
  expect(columns(Array(20).fill("a"), 20)).toHaveLength(20);
  expect(columns(["a", "b"], 2)).toEqual(["a", "b"]);
});

it("draws layers that meet, straight in front and closer together at the back", () => {
  const ends = (d: string) => d.match(/-?[\d.]+/g)?.map(Number) ?? [];
  const [, farTop = 0, , top] = ends(layerOutline(0, 4));
  expect(top).toBe(1);
  expect(farTop).toBeGreaterThan(1);
});
