import { capitalize } from "../lib/format";

const KINDS: Record<string, string> = {
  running: "good",
  live: "good",
  active: "good",
  crashing: "bad",
  failed: "bad",
  suspended: "bad",
  deploying: "warn",
  updating: "warn",
  building: "warn",
  pending: "warn",
};
const WORDS: Record<string, string> = {
  ok: "Ready",
  expired: "Cleaned Up",
  building: "Deploying",
  pending: "Waiting for Approval",
};

/** Always a word and a shape, never color alone. */
export function Status({ value }: { value: string }) {
  return (
    <span className={`status ${KINDS[value] ?? "off"}`}>{WORDS[value] ?? capitalize(value)}</span>
  );
}
