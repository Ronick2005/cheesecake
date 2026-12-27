import { stripes } from "./geometry";
import type { SlabLook } from "./look";

/**
 * A standing slab without a graphics card: a narrow edge towards us, and a flat side on the left
 * and on the right.
 */
export function Slab({ look }: { look: SlabLook }) {
  const isFree = !look.layers.length;
  const side = !isFree && (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none">
      {stripes(look).map(({ top, height, className }) => (
        <rect key={top} className={className} y={top} width={100} height={height} />
      ))}
    </svg>
  );
  return (
    <span className={isFree ? "slab free" : "slab"} aria-hidden="true">
      <span className="side left">{side}</span>
      <span className="side right">{side}</span>
      <span className="edge">{side}</span>
    </span>
  );
}
