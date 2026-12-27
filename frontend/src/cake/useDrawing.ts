import { useEffect, useState, type RefObject } from "react";

let isTooSlow = false; // once is enough, until the page is loaded again
const hasGraphics = () => typeof WebGL2RenderingContext === "function" && !isTooSlow;

interface Drawing {
  dispose: () => void;
}

/**
 * A canvas inside `frame` with a drawing on it. The code for it is large, so it is only loaded
 * here. `isFlat` says that this device can't, and that the page should show something simpler.
 */
export function useDrawing<T extends Drawing>(
  frame: RefObject<HTMLElement | null>,
  load: () => Promise<(canvas: HTMLCanvasElement, giveUp: () => void) => T>,
): { drawing: T | null; isFlat: boolean } {
  const [drawing, setDrawing] = useState<T | null>(null);
  const [isFlat, setFlat] = useState(() => !hasGraphics());

  useEffect(() => {
    if (isFlat) return;
    let isGone = false;
    let made: T | undefined;
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-hidden", "true");
    const giveUp = () => {
      if (!isGone) setFlat(true);
    };
    canvas.addEventListener("webglcontextlost", giveUp);
    load()
      .then((create) => {
        if (isGone) return;
        frame.current?.prepend(canvas);
        made = create(canvas, () => {
          isTooSlow = true;
          giveUp();
        });
        setDrawing(made);
      })
      .catch(giveUp);
    return () => {
      isGone = true;
      setDrawing(null);
      made?.dispose();
      canvas.remove();
    };
  }, [frame, load, isFlat]);

  return { drawing, isFlat };
}
