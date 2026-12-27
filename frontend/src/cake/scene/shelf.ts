/** The row of slabs. One unit is one pixel at the front of the shelf, so it fits the page exactly. */

import {
  Fog,
  Group,
  Mesh,
  MeshPhysicalMaterial,
  PerspectiveCamera,
  PlaneGeometry,
  Raycaster,
  Vector2,
} from "three";
import type { Layout, ShelfView, View } from "../view";
import { buildSlab, disposeSlab, type Size } from "./slab";
import { createPace, createStage } from "./stage";

const DISTANCE = 1050;
const FLOOR = 0.2; // the share of the picture below the slabs
const FORWARD = 105;
const TURN = 0.2;

export function createShelf(canvas: HTMLCanvasElement, giveUp: () => void): ShelfView {
  const { renderer, scene, materials, lamp, mirrored: seen, room, dispose } = createStage(canvas);
  scene.fog = new Fog(0x000000, DISTANCE - 40, DISTANCE + 760);
  const pace = createPace();
  const camera = new PerspectiveCamera();
  const raycaster = new Raycaster();
  let [width, height] = [1, 1];
  let size: Size = { width: 30, height: 200, depth: 380 };
  let places: Layout["places"] = [];
  let built = "";
  let slabs: Group[] = [];
  let mirrored: Group[] = [];

  // A dark polished table. The slabs below it are its reflection.
  const table = new Mesh(
    new PlaneGeometry(1, 1),
    new MeshPhysicalMaterial({
      color: 0x050506,
      envMap: seen,
      roughness: 0.35,
      transparent: true,
      opacity: 0.8,
      envMapIntensity: 0.04,
    }),
  );
  table.rotation.x = -Math.PI / 2;
  table.receiveShadow = true;
  scene.add(table);

  const build = () => {
    for (const slab of slabs) disposeSlab(slab);
    scene.remove(...slabs, ...mirrored);
    slabs = places.map(({ look }, i) => buildSlab(look, size, materials, i + 3));
    mirrored = slabs.map((slab, i) => {
      const copy = slab.clone();
      copy.visible = !!places[i]?.look.layers.length;
      copy.traverse((object) => (object.castShadow = false));
      return copy;
    });
    if (slabs.length) scene.add(...slabs, ...mirrored);
  };

  const setCamera = ({ eye, scroll }: View) => {
    const floor = height * FLOOR;
    const above = size.height * 1.2;
    const near = 200;
    const shrink = near / DISTANCE;
    camera.position.set(eye, above, DISTANCE);
    // The picture stays in its frame while the eye moves, like looking through a window.
    camera.projectionMatrix.makePerspective(
      (scroll - eye) * shrink,
      (scroll + width - eye) * shrink,
      (height - floor - above) * shrink,
      (-floor - above) * shrink,
      near,
      DISTANCE + 900,
    );
    camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
    camera.updateMatrixWorld();
  };

  return {
    arrange(layout) {
      ({ width, height, places } = layout);
      renderer.setPixelRatio(pace.ratio());
      renderer.setSize(width, height, false);
      const gap = places[1] ? places[1].x - (places[0]?.x ?? 0) : 120;
      size = {
        width: Math.min(34, gap * 0.27),
        height: height * (1 - FLOOR) - layout.top,
        depth: Math.min(400, gap * 3.4),
      };
      // Building takes a moment, so only when something looks different.
      const wanted = JSON.stringify([size, places.map(({ look }) => look)]);
      if (wanted !== built) build();
      built = wanted;
    },
    draw(view) {
      const speed = pace.next(performance.now());
      if (speed === "less") renderer.setPixelRatio(pace.ratio());
      if (speed === "hopeless") giveUp();
      setCamera(view);
      slabs.forEach((slab, i) => {
        const place = places[i];
        const open = view.open[i] ?? 0;
        const x = (place?.x ?? 0) + size.width / 2;
        const side = Math.max(-1, Math.min(1, (view.eye - x) / 90));
        slab.position.set(x, 0, open * FORWARD);
        slab.rotation.y = -open * side * TURN;
        const copy = mirrored[i];
        copy?.position.copy(slab.position);
        copy?.rotation.copy(slab.rotation);
        copy?.scale.set(1, -1, 1);
      });
      materials.busy.emissiveIntensity = 1 + view.glow * 14;
      const middle = view.scroll + width / 2;
      room.middle.value.set(middle, size.height * 1.3, 100);
      room.half.value.set(width / 2 + 700, size.height * 1.32, 1000);
      lamp.position.set(middle + (view.eye - middle) * 0.6, size.height * 1.75, 560);
      lamp.target.position.set(middle, size.height * 0.35, -size.depth * 0.3);
      lamp.angle = Math.min(1.25, Math.atan((width / 2 + 200) / 640) + 0.12);
      lamp.shadow.camera.near = 120;
      lamp.shadow.camera.far = width + 1400;
      table.scale.set(width + 2400, 2400, 1);
      table.position.set(middle, 0, -200);
      renderer.render(scene, camera);
    },
    pick(x, y) {
      raycaster.setFromCamera(new Vector2((x / width) * 2 - 1, 1 - (y / height) * 2), camera);
      const hit = raycaster.intersectObjects(slabs, true)[0];
      return hit ? slabs.findIndex((slab) => slab === hit.object.parent) : -1;
    },
    dispose() {
      for (const slab of slabs) disposeSlab(slab);
      table.geometry.dispose();
      table.material.dispose();
      dispose();
    },
  };
}
