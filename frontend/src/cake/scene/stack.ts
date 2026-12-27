/** One slab from the side, where every layer is exactly as high as its row in the page. */

import { Group, OrthographicCamera } from "three";
import type { Kind } from "../look";
import { buildLayer, disposeSlab } from "./slab";
import { createPace, createStage } from "./stage";

const YAW = 0.72; // how far we stand to the right
const THICK = 0.2; // the front, as a share of the picture

export interface StackDrawing {
  draw: (layers: Kind[], width: number, row: number, foot: number) => void;
  dispose: () => void;
}

export function createStack(canvas: HTMLCanvasElement): StackDrawing {
  const { renderer, scene, materials, lamp, room, dispose } = createStage(canvas);
  const camera = new OrthographicCamera();
  const slab = new Group();
  scene.add(slab);
  return {
    draw(layers, width, row, foot) {
      const height = layers.length * row + foot;
      renderer.setPixelRatio(createPace().ratio());
      renderer.setSize(width, height, false);
      disposeSlab(slab);
      slab.clear();
      const free = width - 14; // the glaze and its shadow need a little air
      const size = {
        width: (free * THICK) / Math.cos(YAW),
        depth: (free * (1 - THICK)) / Math.sin(YAW),
      };
      layers.forEach((kind, i) => {
        const y = height - (i + 0.5) * row;
        const isTop = i === 0;
        slab.add(buildLayer(kind, { ...size, height: row }, y, isTop, row * 0.55, 5, materials));
      });
      slab.add(buildLayer("crust", { ...size, height: foot }, foot / 2, false, 0, 0, materials));
      // We walk around it, but never look down on it. So a row stays a row.
      const far = 900;
      camera.position.set(Math.sin(YAW) * far, height / 2, Math.cos(YAW) * far);
      camera.lookAt(0, height / 2, 0);
      const left = -(size.width / 2) * Math.cos(YAW) - 5;
      Object.assign(camera, { left, right: left + width, near: 1, far: 2 * far });
      Object.assign(camera, { top: height / 2, bottom: -height / 2 });
      camera.updateProjectionMatrix();
      room.middle.value.set(0, height * 0.6, 0);
      room.half.value.set(900, height * 0.75, 900);
      lamp.position.set(420, height + 320, 520);
      lamp.target.position.set(0, height * 0.4, -size.depth / 2);
      lamp.angle = 0.9;
      lamp.shadow.camera.near = 50;
      lamp.shadow.camera.far = height + 1600;
      renderer.render(scene, camera);
    },
    dispose() {
      disposeSlab(slab);
      dispose();
    },
  };
}
