/** A folder or zip someone picked in the browser, ready to upload. */

export interface ProjectFile {
  path: string;
  file: File;
}

export interface Project {
  name: string;
  files: ProjectFile[];
  zip?: File;
  /** Files left out because they hold secrets. */
  secrets: string[];
}

const LEAVE_OUT = new Set([
  ".git",
  "node_modules",
  ".venv",
  "venv",
  "__pycache__",
  ".DS_Store",
  ".next",
  "__MACOSX",
  ".ch.json",
]);

const baseName = (path: string) => path.split("/").at(-1) ?? path;
const isSecret = (name: string) =>
  name === ".env" || (name.startsWith(".env.") && name !== ".env.example");

export function toProject(picked: ProjectFile[]): Project {
  const only = picked[0];
  if (picked.length === 1 && only && /\.zip$/i.test(only.path)) {
    const name = baseName(only.path).replace(/\.zip$/i, "");
    return { name, zip: only.file, files: [], secrets: [] };
  }
  const wanted = picked.filter((f) => !f.path.split("/").some((part) => LEAVE_OUT.has(part)));
  const secrets = wanted.filter((f) => isSecret(baseName(f.path))).map((f) => f.path);
  const files = wanted.filter((f) => !isSecret(baseName(f.path)));

  // A picked folder comes as "folder/file". The project is what is inside.
  const tops = new Set(files.map((f) => f.path.split("/")[0]));
  const top = [...tops][0];
  if (tops.size === 1 && top && files.every((f) => f.path.includes("/"))) {
    const inside = files.map((f) => ({ ...f, path: f.path.slice(top.length + 1) }));
    const prefix = `${top}/`;
    return { name: top, files: inside, secrets: secrets.map((path) => path.replace(prefix, "")) };
  }
  return { name: "", files, secrets };
}

export function projectSize({ zip, files }: Project): number {
  return zip ? zip.size : files.reduce((total, { file }) => total + file.size, 0);
}

/** What the server will most likely make of it, or null if it would refuse. */
export function projectKind({ zip, files }: Project): string | null {
  if (zip) return "Zip file";
  const has = (path: string) => files.some((f) => f.path === path);
  if (has("Dockerfile")) return "Dockerfile";
  if (has("package.json")) return "Node.js project";
  if (has("requirements.txt")) return "Python project";
  return has("index.html") ? "Plain website" : null;
}

async function readEntry(
  entry: FileSystemEntry,
  folder: string,
  found: ProjectFile[],
): Promise<void> {
  if (LEAVE_OUT.has(entry.name)) return;
  if (entry instanceof FileSystemFileEntry) {
    const file = await new Promise<File>((resolve, reject) => entry.file(resolve, reject));
    found.push({ path: folder + entry.name, file });
    return;
  }
  const reader = (entry as FileSystemDirectoryEntry).createReader();
  for (;;) {
    // Browsers hand out at most 100 entries at a time.
    const batch = await new Promise<FileSystemEntry[]>((resolve, reject) =>
      reader.readEntries(resolve, reject),
    );
    if (!batch.length) return;
    for (const child of batch) await readEntry(child, `${folder}${entry.name}/`, found);
  }
}

export async function readDrop(items: DataTransferItemList): Promise<ProjectFile[]> {
  // The list empties itself after the first await, so take everything out now.
  const entries = [...items].map((item) => item.webkitGetAsEntry()).filter((entry) => !!entry);
  const found: ProjectFile[] = [];
  for (const entry of entries) await readEntry(entry, "", found);
  return found;
}
