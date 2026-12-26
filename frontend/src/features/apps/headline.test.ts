import { expect, it } from "vitest";
import { headline } from "./headline";

const apps = (...states: string[]) => states.map((status, i) => ({ name: `app${i}`, status }));

it.each([
  [[], "The whole cake is yours"],
  [["running"], "app0 is running"],
  [["stopped"], "app0 is stopped"],
  [["running", "running"], "All 2 apps are running"],
  [["running", "stopped"], "1 of 2 apps are running"],
  [["running", "deploying"], "Deploying app1"],
  [["crashing", "deploying"], "app0 keeps crashing"],
  [["crashing", "crashing"], "2 apps keep crashing"],
])("%j: %s", (states, text) => {
  expect(headline(apps(...states))).toBe(text);
});
