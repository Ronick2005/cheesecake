import type { Version } from "../api/client";

const HEIGHT = 56;
const wall = (height: number) => `M6 0V${height}A74 11 0 0 0 154 ${height}V0A74 11 0 0 1 6 0Z`;

interface Props {
  version: Pick<Version, "id" | "status">;
  index: number;
}

/** One version of an app. The first one gets the icing on top. */
export function Layer({ version, index }: Props) {
  return (
    <span className={`layer ${version.status}${index % 2 ? " alt" : ""}`} aria-hidden="true">
      <svg viewBox={`0 0 160 ${HEIGHT}`} preserveAspectRatio="none">
        <path className="wall" d={wall(HEIGHT)} />
        {index === 0 && <ellipse className="lid" cx={80} cy={0} rx={74} ry={11} />}
      </svg>
      <b>{version.id}</b>
    </span>
  );
}

/** The crust and the plate under a stack of layers. */
export function LayerBase() {
  return (
    <svg className="layer base" viewBox="0 0 160 34" preserveAspectRatio="none" aria-hidden="true">
      <ellipse className="dish" cx={80} cy={16} rx={79} ry={14} />
      <path className="wall" d={wall(10)} />
    </svg>
  );
}
