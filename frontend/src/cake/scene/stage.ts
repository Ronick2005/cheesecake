/** What the shelf and the stack of versions have in common: a renderer with lights and materials. */

import {
  Color,
  HemisphereLight,
  NeutralToneMapping,
  PCFShadowMap,
  Scene,
  SpotLight,
  Vector3,
  WebGLRenderer,
  type Texture,
} from "three";
import { createMaterials, studio, type Materials, type Room } from "./materials";

export interface Stage {
  renderer: WebGLRenderer;
  scene: Scene;
  materials: Materials;
  /** What glossy things mirror. */
  mirrored: Texture;
  room: Room;
  lamp: SpotLight;
  dispose: () => void;
}

export function createStage(canvas: HTMLCanvasElement): Stage {
  const renderer = new WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    // Without a graphics card this would be slow. Then the flat slabs are better.
    failIfMajorPerformanceCaveat: true,
  });
  renderer.toneMapping = NeutralToneMapping;
  renderer.toneMappingExposure = 1.15;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  const scene = new Scene();
  const room = { middle: { value: new Vector3() }, half: { value: new Vector3(1, 1, 1) } };
  const light = studio(renderer);
  const materials = createMaterials(light.texture, room);
  // One lamp in the middle, in front of the slabs. Each slab puts the next one in its shadow.
  const lamp = new SpotLight(new Color(1, 0.96, 0.9), 3.3, 0, 1.2, 0.6, 0);
  lamp.castShadow = true;
  lamp.shadow.mapSize.set(2048, 2048);
  lamp.shadow.radius = 6;
  lamp.shadow.bias = -0.0002;
  lamp.shadow.normalBias = 1.5;
  scene.add(lamp, lamp.target, new HemisphereLight(0xffffff, 0x30261c, 0.2));
  return {
    renderer,
    scene,
    materials,
    mirrored: light.texture,
    room,
    lamp,
    dispose() {
      lamp.dispose();
      materials.dispose();
      light.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}

const SLOW_MS = 26;
const HOPELESS_MS = 60;
const PAUSE_MS = 1000;
const ENOUGH = 20;
const LEAST = 0.75;

/**
 * Sharp on fine screens, without drawing more than anyone could see. When a device can't keep up,
 * it gets a picture with fewer pixels, and when that is not enough either, none at all.
 */
export function createPace() {
  let ratio = Math.min(window.devicePixelRatio || 1, 2);
  let last = 0;
  let frames = 0;
  let total = 0;
  return {
    ratio: () => ratio,
    /** Call this for every frame. */
    next(now: number): "fine" | "less" | "hopeless" {
      const passed = now - last;
      last = now;
      if (passed > PAUSE_MS) return "fine";
      total += passed;
      if (++frames < ENOUGH) return "fine";
      const average = total / frames;
      [frames, total] = [0, 0];
      if (ratio <= LEAST) return average > HOPELESS_MS ? "hopeless" : "fine";
      if (average <= SLOW_MS) return "fine";
      ratio = Math.max(LEAST, ratio / (average > HOPELESS_MS ? 3 : 1.5));
      return "less";
    },
  };
}
