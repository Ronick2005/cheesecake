/** Build output without keep-alive marks and terminal colors. */
export const plainText = (text: string) =>
  // eslint-disable-next-line no-control-regex
  text.replaceAll("\0", "").replace(/\x1b\[[0-9;]*m/g, "");

const NOISE = /^#\d+ (DONE|CACHED|exporting|naming|unpacking|transferring|resolve|sha256)/;

/** The part of the output that explains a failure. */
export function lastWords(log: string): string {
  const lines = log.split("\n");
  const start = lines.lastIndexOf("Starting...");
  const end = start >= 0 ? lines.slice(start + 1) : lines.filter((l) => !NOISE.test(l)).slice(-25);
  return end.join("\n").trim();
}
