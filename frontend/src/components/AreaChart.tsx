const WIDTH = 600;
const HEIGHT = 120;

export interface ChartPoint {
  label: string;
  value: number | null;
}

interface Props {
  points: ChartPoint[];
  max: number;
  label: string;
  format: (value: number) => string;
}

/** Positions of values that follow each other without a gap. */
function findRuns(points: ChartPoint[]): number[][] {
  const runs: number[][] = [];
  points.forEach(({ value }, i) => {
    if (value === null) return;
    const hasNeighbor = i > 0 && points[i - 1]?.value !== null;
    if (hasNeighbor) runs.at(-1)?.push(i);
    else runs.push([i]);
  });
  return runs;
}

/** Gaps stay gaps: nothing is drawn where nothing was measured. */
export function AreaChart({ points, max, label, format }: Props) {
  const step = WIDTH / Math.max(points.length - 1, 1);
  const x = (index: number) => index * step;
  const y = (value: number) => HEIGHT - 2 - (value / max) * (HEIGHT - 8);
  return (
    <svg
      className="chart"
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      preserveAspectRatio="none"
      role="img"
      aria-label={label}
    >
      {[0.25, 0.5, 0.75].map((share) => (
        <line
          key={share}
          className="grid"
          x1={0}
          x2={WIDTH}
          y1={HEIGHT * share}
          y2={HEIGHT * share}
        />
      ))}
      {findRuns(points).map((run) => {
        const first = run[0] ?? 0;
        const left = x(first);
        const right = run.length > 1 ? x(run.at(-1) ?? first) : left + 6;
        const heights = run.map((i) => `${x(i).toFixed(1)} ${y(points[i]?.value ?? 0).toFixed(1)}`);
        if (run.length === 1)
          heights.push(`${right.toFixed(1)} ${y(points[first]?.value ?? 0).toFixed(1)}`);
        const line = heights.join("L");
        return (
          <g key={first}>
            <path
              className="fill"
              d={`M${left.toFixed(1)} ${HEIGHT}L${line}L${right.toFixed(1)} ${HEIGHT}Z`}
            />
            <path className="line" d={`M${line}`} />
          </g>
        );
      })}
      {points.map(
        ({ value, label: when }, i) =>
          value !== null && (
            <rect
              key={i}
              className="hit"
              x={x(i) - WIDTH / points.length / 2}
              y={0}
              width={WIDTH / points.length}
              height={HEIGHT}
            >
              <title>{`${when}: ${format(value)}`}</title>
            </rect>
          ),
      )}
    </svg>
  );
}
