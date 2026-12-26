import { describe, expect, it } from "vitest";
import { changesFrom, mergeRows, toRows } from "./env-rows";

const saved = { B: "2", A: "1" };

describe("changesFrom", () => {
  it("sends only what changed", () => {
    const rows = mergeRows(toRows(saved), { A: "one", C: "3" }).filter((row) => row.name !== "B");
    expect(changesFrom(saved, rows)).toEqual({ set: { A: "one", C: "3" }, unset: ["B"] });
  });
  it("sends nothing when nothing changed", () => {
    expect(changesFrom(saved, toRows(saved))).toBeNull();
  });
  it("ignores empty rows and refuses unclear ones", () => {
    const row = { id: 9, name: "", value: "", isSaved: false };
    expect(changesFrom(saved, [...toRows(saved), row])).toBeNull();
    expect(() => changesFrom(saved, [{ ...row, value: "x" }])).toThrow("needs a name");
    expect(() => changesFrom(saved, [...toRows(saved), { ...row, name: "A" }])).toThrow("twice");
  });
});
