import type { ProjectFile } from "./project";

const BLOCK = 512;
const encoder = new TextEncoder();
const padding = (size: number) => new Uint8Array((BLOCK - (size % BLOCK)) % BLOCK);

function header(name: Uint8Array, size: number, type: "0" | "L"): Uint8Array<ArrayBuffer> {
  const block = new Uint8Array(BLOCK);
  const put = (text: string, offset: number) => block.set(encoder.encode(text), offset);
  block.set(name.slice(0, 100), 0);
  put("0000644\0", 100); // mode
  put("0000000\0", 108); // user
  put("0000000\0", 116); // group
  put(`${size.toString(8).padStart(11, "0")} `, 124);
  put("00000000000 ", 136); // time
  put("        ", 148); // the checksum counts itself as spaces
  put(type, 156);
  put("ustar\x0000", 257);
  const sum = block.reduce((total, byte) => total + byte, 0);
  put(`${sum.toString(8).padStart(6, "0")}\0 `, 148);
  return block;
}

/** Packs a folder without copying its files into memory. */
export function tar(files: ProjectFile[]): Blob {
  const parts: BlobPart[] = [];
  for (const { path, file } of files) {
    const name = encoder.encode(path);
    if (name.length > 100) {
      const size = name.length + 1;
      const label = encoder.encode("././@LongLink");
      parts.push(header(label, size, "L"), name, new Uint8Array(1), padding(size));
    }
    parts.push(header(name, file.size, "0"), file, padding(file.size));
  }
  parts.push(new Uint8Array(2 * BLOCK));
  return new Blob(parts);
}
