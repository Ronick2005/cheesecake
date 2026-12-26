import type { Schemas } from "../../api/client";

/** Where a version came from, as in "from the terminal". */
export const SOURCES: Record<string, string | undefined> = {
  terminal: "the terminal",
  github: "GitHub Actions",
  browser: "the browser",
  push: "GitHub",
};

export const branchUrl = ({ repo, branch }: Schemas["Source"]) =>
  `https://github.com/${repo}/tree/${branch.split("/").map(encodeURIComponent).join("/")}`;
