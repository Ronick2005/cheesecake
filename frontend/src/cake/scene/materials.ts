/** Glaze, cheesecake and biscuit: what light does on each of them. */

import {
  BackSide,
  BoxGeometry,
  Color,
  DataTexture,
  DataUtils,
  HalfFloatType,
  LinearFilter,
  LinearMipmapLinearFilter,
  Mesh,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  PMREMGenerator,
  RGBAFormat,
  RepeatWrapping,
  Scene,
  ShaderChunk,
  Vector3,
  type Texture,
  type WebGLRenderer,
} from "three";
import type { Kind } from "../look";

/** The same "random" numbers every time, so the cake always looks the same. */
export function dice(seed: number): () => number {
  let state = seed * 2654435761;
  return () => {
    state = Math.imul(state ^ (state >>> 15), 2246822519);
    state = Math.imul(state ^ (state >>> 13), 3266489917);
    return ((state ^= state >>> 16) >>> 0) / 4294967296;
  };
}

/** A seamless height map. Several sizes of bumps on top of each other. */
function bumps(
  size: number,
  sizes: [cells: number, height: number][],
  sharpness: number,
  darkest = 0,
) {
  const heights = new Float32Array(size * size);
  sizes.forEach(([cells, height], n) => {
    const random = dice(n + 7 + cells);
    const grid = Array.from({ length: cells * cells }, random);
    const at = (x: number, y: number) => grid[(y % cells) * cells + (x % cells)] ?? 0;
    const smooth = (t: number) => t * t * (3 - 2 * t);
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const [u, v] = [(x / size) * cells, (y / size) * cells];
        const [i, j] = [Math.floor(u), Math.floor(v)];
        const [a, b] = [smooth(u - i), smooth(v - j)];
        const upper = at(i, j) * (1 - a) + at(i + 1, j) * a;
        const lower = at(i, j + 1) * (1 - a) + at(i + 1, j + 1) * a;
        const index = y * size + x;
        heights[index] = (heights[index] ?? 0) + (upper * (1 - b) + lower * b) * height;
      }
    }
  });
  // Half floats: with only 256 steps, the smooth waves would turn into terraces.
  const data = new Uint16Array(size * size * 4);
  heights.forEach((height, i) => {
    const share = Math.min(1, Math.max(0, height)) ** sharpness;
    const value = DataUtils.toHalfFloat(darkest + (1 - darkest) * share);
    data.set([value, value, value, DataUtils.toHalfFloat(1)], i * 4);
  });
  const texture = new DataTexture(data, size, size, RGBAFormat, HalfFloatType);
  texture.wrapS = texture.wrapT = RepeatWrapping;
  texture.magFilter = LinearFilter;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.anisotropy = 8;
  texture.needsUpdate = true;
  return texture;
}

/** The room around the slabs, in their own units. It decides where in it a reflection ends. */
export interface Room {
  middle: { value: Vector3 };
  half: { value: Vector3 };
}

const IN_ROOM = `
  uniform vec3 roomMiddle;
  uniform vec3 roomHalf;
  /** Follows a reflected ray from this very spot to the wall of the room. */
  vec3 inRoom(vec3 ray) {
    vec3 spot = (inverse(viewMatrix) * vec4(-vViewPosition, 1.0)).xyz - roomMiddle;
    vec3 way = max((roomHalf - spot) / ray, (-roomHalf - spot) / ray);
    return normalize((spot + ray * min(min(way.x, way.y), way.z)) / roomHalf);
  }
`;

/** A lamp far away would be mirrored the same everywhere. In a room, reflections move and bend. */
function mirrorRoom(material: MeshPhysicalMaterial, room: Room): void {
  const chunk = ShaderChunk.envmap_physical_pars_fragment;
  const mirrored = chunk.replace("envMapRotation * reflectVec", "inRoom(reflectVec)");
  material.onBeforeCompile = (shader) => {
    shader.uniforms.roomMiddle = room.middle;
    shader.uniforms.roomHalf = room.half;
    shader.fragmentShader = shader.fragmentShader.replace(
      "#include <envmap_physical_pars_fragment>",
      IN_ROOM + mirrored,
    );
  };
}

/** A dark photo studio with a few lamps, as a cube from -1 to 1. Everything glossy mirrors it. */
export function studio(renderer: WebGLRenderer): { texture: Texture; dispose: () => void } {
  const room = new Scene();
  const walls = new Mesh(
    new BoxGeometry(2, 2, 2),
    new MeshBasicMaterial({ color: 0x07080b, side: BackSide }),
  );
  room.add(walls);
  const lamp = (brightness: number, [w, h, d]: number[], [x, y, z]: number[]) => {
    const color = new Color(1, 0.97, 0.93).multiplyScalar(brightness);
    const mesh = new Mesh(new BoxGeometry(w, h, d), new MeshBasicMaterial({ color }));
    mesh.position.set(x ?? 0, y ?? 0, z ?? 0);
    room.add(mesh);
  };
  // Behind the slabs: a row of tall windows. Their sides mirror them as upright streaks.
  for (let i = -5; i <= 5; i++) {
    lamp(1.6, [0.028, 1.3, 0.01], [i * 0.18, -0.34, -0.985]);
    lamp(0.35, [0.05, 1.3, 0.01], [i * 0.18 + 0.055, -0.34, -0.985]);
  }
  // Behind the camera: narrow strips for the fronts.
  for (let i = -6; i <= 6; i++) lamp(4, [0.02, 1.6, 0.01], [i * 0.15 + 0.04, 0, 0.985]);
  lamp(7, [1.7, 0.01, 0.35], [0, 0.985, 0.1]); // above
  const generator = new PMREMGenerator(renderer);
  const target = generator.fromScene(room, 0, 0.01, 10, { size: 512 });
  generator.dispose();
  room.traverse((object) => {
    if (object instanceof Mesh) {
      (object.geometry as BoxGeometry).dispose();
      (object.material as MeshBasicMaterial).dispose();
    }
  });
  return { texture: target.texture, dispose: () => target.dispose() };
}

export type Materials = Record<Kind | "crust" | "glass" | "busy", MeshPhysicalMaterial> & {
  dispose: () => void;
};

export function createMaterials(envMap: Texture, room: Room): Materials {
  const pores = bumps(256, [[9, 0.25], [47, 0.35], [127, 0.4]], 0.45); // prettier-ignore
  const crumbs = bumps(256, [[17, 0.3], [37, 0.45], [71, 0.35]], 1.6); // prettier-ignore
  const spots = bumps(256, [[5, 0.5], [13, 0.3], [41, 0.2]], 1, 0.78); // prettier-ignore
  const waves = bumps(256, [[3, 0.6], [7, 0.4]], 1); // prettier-ignore

  const glaze = (color: number, deep: number) =>
    new MeshPhysicalMaterial({
      envMap,
      color,
      emissive: deep, // light that comes back out of the jelly
      roughness: 0.14,
      bumpMap: waves,
      bumpScale: 0.5,
      clearcoat: 1,
      clearcoatRoughness: 0.03,
      ior: 1.6,
      envMapIntensity: 0.9,
    });
  const cake = (color: number, deep: number) =>
    new MeshPhysicalMaterial({
      envMap,
      color,
      emissive: deep,
      map: spots,
      roughness: 0.38,
      bumpMap: pores,
      bumpScale: 0.5,
      clearcoat: 1,
      clearcoatRoughness: 0.1,
      envMapIntensity: 0.9,
    });
  const glass = (color: number, opacity: number) =>
    new MeshPhysicalMaterial({
      envMap,
      color,
      roughness: 0.08,
      metalness: 0,
      clearcoat: 1,
      clearcoatRoughness: 0.04,
      envMapIntensity: 0.3,
      transparent: true,
      opacity,
      depthWrite: false,
    });
  const all = {
    live: glaze(0x111db4, 0x03072e),
    busy: glaze(0x111db4, 0x03072e),
    bad: glaze(0xb3101c, 0x1c0103),
    custard: cake(0xffb52e, 0x331a00),
    cream: cake(0xfff0d2, 0x2e2110),
    old: cake(0x77777a, 0x050505),
    ghost: glass(0xff6a60, 0.3),
    glass: glass(0xaeb6c4, 0.13),
    crust: new MeshPhysicalMaterial({
      envMap,
      color: 0x8f4e20,
      emissive: 0x120600,
      roughness: 0.78,
      bumpMap: crumbs,
      bumpScale: 3.5,
      clearcoat: 0.18,
      clearcoatRoughness: 0.5,
      envMapIntensity: 0.35,
    }),
  };
  for (const material of Object.values(all)) mirrorRoom(material, room);
  return {
    ...all,
    dispose() {
      for (const material of Object.values(all)) material.dispose();
      for (const texture of [pores, crumbs, waves, spots]) texture.dispose();
    },
  };
}
