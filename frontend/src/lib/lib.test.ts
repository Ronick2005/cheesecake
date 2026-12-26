import { describe, expect, it } from "vitest";
import { parseEnv } from "./env";
import { formatAge, formatDuration, formatPercent, formatSize, slugify } from "./format";
import { lastWords, plainText } from "./log";
import { projectKind, toProject } from "./project";
import { tar } from "./tar";

const file = (path: string, text = "x") => ({ path, file: new File([text], path) });

describe("format", () => {
  it("does not round an outage away", () => {
    expect(formatPercent(1)).toBe("100%");
    expect(formatPercent(0.9994)).toBe("99.9%");
    expect(formatPercent(0.98999)).toBe("98.9%");
    expect(formatPercent(null)).toBe("");
  });
  it("writes sizes, durations and ages", () => {
    expect(formatSize(1)).toBe("1 KB");
    expect(formatSize(5 * 2 ** 20)).toBe("5.0 MB");
    expect(formatDuration(75)).toBe("1 min 15 s");
    expect(formatAge(1000, 1030)).toBe("just now");
    expect(formatAge(1000, 1000 + 7200)).toBe("2 h ago");
  });
  it("makes app names", () => {
    expect(slugify("My Shop!")).toBe("my-shop");
    expect(slugify("2024 site")).toBe("site");
  });
});

describe("parseEnv", () => {
  it("reads quotes, comments and export", () => {
    const text = `# mine\nexport A=1\nB="x # y" # note\nC='it''s'\nD=plain # note\nE=\r\nF=a=b`;
    expect(parseEnv(text)).toEqual({ A: "1", B: "x # y", C: "it''s", D: "plain", E: "", F: "a=b" });
  });
  it("names the line it does not understand", () => {
    expect(() => parseEnv("A=1\nhello")).toThrow("hello");
    expect(() => parseEnv("1A=1")).toThrow("NAME=value");
  });
});

describe("log", () => {
  it("removes pings and colors", () => {
    expect(plainText("a\0\x1b[31mb\x1b[0m")).toBe("ab");
  });
  it("shows what the app said before it crashed, or the end of the build", () => {
    expect(lastWords("#1 build\nStarting...\nboom")).toBe("boom");
    expect(lastWords("#1 DONE 0.1s\nerror: no")).toBe("error: no");
  });
});

describe("toProject", () => {
  it("takes the folder's name and leaves secrets and libraries out", () => {
    const names = ["site/index.html", "site/.env", "site/.env.example", "site/node_modules/a.js"];
    const project = toProject(names.map((name) => file(name)));
    expect(project.name).toBe("site");
    expect(project.files.map((f) => f.path)).toEqual(["index.html", ".env.example"]);
    expect(project.secrets).toEqual([".env"]);
    expect(projectKind(project)).toBe("Plain website");
  });
  it("sends a zip as it is", () => {
    const project = toProject([file("My Site.ZIP")]);
    expect([project.name, projectKind(project)]).toEqual(["My Site", "Zip file"]);
  });
  it("knows what it cannot build", () => {
    expect(projectKind(toProject([file("notes.txt")]))).toBeNull();
  });
});

describe("tar", () => {
  it("writes names, sizes and checksums that tar programs accept", async () => {
    const long = `${"folder/".repeat(20)}தோட்டம்.txt`;
    const bytes = new Uint8Array(
      await tar([file("a.txt", "hello"), file(long, "deep")]).arrayBuffer(),
    );
    const text = (from: number, to: number) => new TextDecoder().decode(bytes.slice(from, to));
    expect(text(0, 5)).toBe("a.txt");
    expect(parseInt(text(124, 135), 8)).toBe(5);
    expect(text(257, 262)).toBe("ustar");
    expect(text(512, 517)).toBe("hello");
    const header = bytes.slice(0, 512).fill(32, 148, 156);
    expect(parseInt(text(148, 154), 8)).toBe(header.reduce((a, b) => a + b, 0));
    expect(text(1024, 1037)).toBe("././@LongLink");
    expect(bytes.length % 512).toBe(0);
  });
});
