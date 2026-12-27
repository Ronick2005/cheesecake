import { useEffect, useRef } from "react";
import { layerOutline } from "./geometry";
import type { Kind } from "./look";
import { useDrawing } from "./useDrawing";

const load = () => import("./scene/stack").then((module) => module.createStack);

/** A slab next to a list. Every layer is as high as a row, and the crust ends below the last one. */
export function Layers({ layers }: { layers: Kind[] }) {
  const frame = useRef<HTMLDivElement>(null);
  const { drawing, isFlat } = useDrawing(frame, load);
  const key = layers.join(" ");

  useEffect(() => {
    const element = frame.current;
    if (!drawing || !element) return;
    const kinds = key.split(" ") as Kind[];
    const draw = () => {
      const foot = parseFloat(getComputedStyle(element).paddingBottom);
      const row = (element.clientHeight - foot) / kinds.length;
      drawing.draw(kinds, element.clientWidth, row, foot);
    };
    draw();
    const sizes = new ResizeObserver(draw);
    sizes.observe(element);
    return () => sizes.disconnect();
  }, [drawing, key]);

  return (
    <div className="layers" ref={frame} aria-hidden="true">
      {isFlat && (
        <>
          {layers.map((kind, index) => (
            <svg key={index} viewBox="0 0 160 56" preserveAspectRatio="none">
              <path className={kind} d={layerOutline(index, layers.length)} />
            </svg>
          ))}
          <svg className="base" viewBox="0 0 160 16" preserveAspectRatio="none">
            <path className="crust" d={layerOutline(layers.length, layers.length, 16)} />
          </svg>
        </>
      )}
    </div>
  );
}
