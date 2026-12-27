/** A slab as real layers: rounded blocks, and on top a glaze that runs down over the next one. */

import {
  BufferAttribute,
  ExtrudeGeometry,
  Group,
  Mesh,
  Shape,
  type BufferGeometry,
  type MeshPhysicalMaterial,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { toCreasedNormals } from "three/addons/utils/BufferGeometryUtils.js";
import type { SlabLook } from "../look";
import { dice, type Materials } from "./materials";

export interface Size {
  width: number;
  height: number;
  depth: number;
}

const CRUST = 0.1;
const TEXTURE_PX = 150;

/** Textures keep their real size on every block, whatever its proportions. */
function mapBySize(geometry: BufferGeometry): BufferGeometry {
  const position = geometry.getAttribute("position");
  const normal = geometry.getAttribute("normal");
  const uv = new Float32Array(position.count * 2);
  for (let i = 0; i < position.count; i++) {
    const [x, y, z] = [position.getX(i), position.getY(i), position.getZ(i)];
    const [a, b, c] = [normal.getX(i), normal.getY(i), normal.getZ(i)].map(Math.abs);
    const [ax = 0, by = 0, cz = 0] = [a, b, c];
    const [u, v] = ax >= by && ax >= cz ? [z, y] : by >= cz ? [x, z] : [x, y];
    uv.set([u / TEXTURE_PX, v / TEXTURE_PX], i * 2);
  }
  geometry.setAttribute("uv", new BufferAttribute(uv, 2));
  return geometry;
}

function block(width: number, height: number, depth: number, radius: number): BufferGeometry {
  const most = Math.min(width, height, depth) / 2 - 0.01;
  const geometry = new RoundedBoxGeometry(width, height, depth, 4, Math.min(radius, most));
  return mapBySize(geometry);
}

/** The large flat faces get one direction. Otherwise reflections bend along their triangles. */
function flattenCaps(geometry: BufferGeometry): void {
  geometry.computeBoundingBox();
  const position = geometry.getAttribute("position");
  const normal = geometry.getAttribute("normal");
  const end = geometry.boundingBox?.max.x ?? 0;
  for (let i = 0; i < position.count; i += 3) {
    const xs = [position.getX(i), position.getX(i + 1), position.getX(i + 2)];
    if (!xs.every((x) => Math.abs(Math.abs(x) - end) < 0.01)) continue;
    for (let k = 0; k < 3; k++) normal.setXYZ(i + k, Math.sign(xs[k] ?? 1), 0, 0);
  }
}

/** The top layer, seen from the side, with drops along its lower edge. */
function glaze(width: number, height: number, depth: number, room: number, seed: number) {
  const random = dice(seed);
  const bevel = 4;
  const [near, far] = [bevel, depth - bevel];
  const [top, low] = [height - bevel, bevel];
  const shape = new Shape();
  shape.moveTo(near + 3, top);
  shape.lineTo(far - 3, top);
  shape.quadraticCurveTo(far, top, far, top - 3);
  shape.lineTo(far, low);
  // Back along the lower edge, one drop after the other.
  let at = far;
  for (;;) {
    const wide = 12 + random() * 13;
    const gap = 9 + random() * 30;
    const long = room * (0.12 + 0.88 * random() ** 1.7);
    const start = at - gap;
    const end = start - wide;
    if (end < near + 8) break;
    const [neck, soft] = [wide * 0.12, Math.min(9, gap / 2)];
    shape.lineTo(start + soft, low);
    shape.quadraticCurveTo(start - neck, low, start - neck, low - soft);
    shape.lineTo(start - neck, low - Math.max(soft, long - wide * 0.6));
    // A heavier end, as a drop has.
    shape.bezierCurveTo(
      start + neck, low - long - wide * 0.1,
      start - wide * 0.2, low - long - wide * 0.55,
      (start + end) / 2, low - long - wide * 0.55,
    ); // prettier-ignore
    shape.bezierCurveTo(
      end + wide * 0.2, low - long - wide * 0.55,
      end - neck, low - long - wide * 0.1,
      end + neck, low - Math.max(soft, long - wide * 0.6),
    ); // prettier-ignore
    shape.lineTo(end + neck, low - soft);
    shape.quadraticCurveTo(end + neck, low, end - soft, low);
    at = end - soft;
  }
  shape.lineTo(near, low);
  shape.lineTo(near, top - 3);
  shape.quadraticCurveTo(near, top, near + 3, top);
  const solid = new ExtrudeGeometry(shape, {
    depth: width - 2 * bevel,
    bevelThickness: bevel,
    bevelSize: bevel,
    bevelSegments: 6,
    curveSegments: 10,
  });
  // From "drawn on paper" to standing: its length goes away from us, its depth across.
  solid.translate(0, -height / 2, -(width - 2 * bevel) / 2);
  solid.rotateY(Math.PI / 2);
  solid.translate(0, 0, depth / 2);
  const smooth = toCreasedNormals(solid, 0.7);
  solid.dispose();
  flattenCaps(smooth);
  return mapBySize(smooth);
}

function part(geometry: BufferGeometry, material: MeshPhysicalMaterial, y: number, depth: number) {
  const mesh = new Mesh(geometry, material);
  mesh.position.set(0, y, -depth / 2);
  mesh.castShadow = mesh.receiveShadow = !material.transparent;
  return mesh;
}

/** One layer, with its middle at the height `y` and its front at z = 0. */
export function buildLayer(
  kind: keyof Omit<Materials, "dispose">,
  { width, height, depth }: Size,
  y: number,
  isTop: boolean,
  roomForDrops: number,
  seed: number,
  materials: Materials,
): Mesh {
  const material = materials[kind];
  if (isTop && !material.transparent) {
    return part(glaze(width + 4, height, depth + 3, roomForDrops, seed), material, y, depth);
  }
  const isCake = kind !== "crust" && !material.transparent;
  const inset = kind === "cream" ? 2.4 : kind === "crust" ? 1 : 0;
  // Layers of cake press into each other a little, so that no light comes through.
  const shape = block(width - inset, height + (isCake ? 1.5 : 0), depth - inset, isCake ? 6 : 4);
  return part(shape, material, y, depth);
}

/** Stands on y = 0, with its front at z = 0. */
export function buildSlab(look: SlabLook, size: Size, materials: Materials, seed: number): Group {
  const slab = new Group();
  const add = (kind: Parameters<typeof buildLayer>[0], height: number, y: number, room = 0) =>
    slab.add(buildLayer(kind, { ...size, height }, y, room > 0, room, seed, materials));
  if (!look.layers.length) {
    add("glass", size.height, size.height / 2);
    return slab;
  }
  const foot = size.height * CRUST;
  const each = (size.height - foot) / look.layers.length;
  add("crust", foot, foot / 2);
  look.layers.forEach((kind, i) => {
    const drops = i ? 0 : Math.min((look.layers.length > 1 ? each : foot) * 0.62, 46);
    add(
      look.isBusy && kind === "live" ? "busy" : kind,
      each,
      size.height - each * (i + 0.5),
      drops,
    );
  });
  return slab;
}

export function disposeSlab(slab: Group): void {
  slab.traverse((object) => {
    if (object instanceof Mesh) (object.geometry as BufferGeometry).dispose();
  });
}
