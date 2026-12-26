import { Link } from "react-router";
import type { App } from "../api/client";
import {
  HEIGHT,
  layOut,
  PLATE,
  pointAt,
  spread,
  stripes,
  toPath,
  type Point,
  type Slot,
} from "./geometry";

const LONGEST_NAME = 15;
const LOOKS: Record<string, string> = {
  running: "running",
  crashing: "crashing",
  deploying: "deploying",
  updating: "deploying",
  stopped: "stopped",
};

type Cut = Slot<App> & { item: App };

interface Props {
  apps: App[];
  capacity: number;
  /** Let the slices settle onto the plate. */
  isFresh: boolean;
}

/** The tenant's whole cake, one slice per app. */
export function Cake({ apps, capacity, isFresh }: Props) {
  const slots = layOut(apps, capacity);
  const cuts = slots.filter((slot): slot is Cut => !!slot.item);
  // Those at the back first, so the ones in front cover them.
  const fromTheBack = cuts.toSorted((a, b) => Math.sin(a.middle) - Math.sin(b.middle));
  return (
    <svg
      className={isFresh ? "cake fresh" : "cake"}
      viewBox="0 0 640 340"
      role="group"
      aria-label="Your apps, one slice each"
    >
      <ellipse className="plate-edge" cx={PLATE.x} cy={PLATE.y + 7} rx={214} ry={109} />
      <ellipse className="plate" cx={PLATE.x} cy={PLATE.y} rx={214} ry={109} />
      {slots
        .filter((slot) => !slot.item)
        .map(({ from, to }) => (
          <path
            key={from}
            className="free"
            d={toPath([
              pointAt(0, 0, HEIGHT),
              ...spread(from + 0.03, to - 0.03, 8).map((angle) => pointAt(angle, 0.97, HEIGHT)),
            ])}
          />
        ))}
      {fromTheBack.map((cut) => (
        <Slice key={cut.item.name} {...cut} />
      ))}
      {cuts.map(({ item, middle }) => (
        <SliceName key={item.name} name={item.name} middle={middle} />
      ))}
    </svg>
  );
}

function Slice({ item: app, from, middle, to }: Cut) {
  const arc = spread(from, to, 14);
  const front = arc.filter((angle) => Math.sin(angle) >= -0.01);
  const center = pointAt(0, 0, 0);
  const [x, y] = pointAt(middle, 0.7, -5);
  const outward = `translate(${(12 * Math.cos(middle)).toFixed(1)} ${(6 * Math.sin(middle)).toFixed(1)})`;
  const edge = (angle: number) => pointAt(angle, 1, 0);
  return (
    <Link
      to={`/apps/${app.name}`}
      className={`slice-link ${LOOKS[app.status] ?? "none"}`}
      aria-label={`${app.name}, ${app.status}`}
    >
      <g transform={outward}>
        <g className="lift">
          {Math.cos(from) < 0 && <Side app={app} edge={[center, edge(from)]} shade="side-a" />}
          {Math.cos(to) > 0 && <Side app={app} edge={[center, edge(to)]} shade="side-b" />}
          {front.length > 1 && <Side app={app} edge={front.map(edge)} shade="wall" />}
          <path className="top" d={toPath([center, ...arc.map(edge)])} />
          <circle className="berry" cx={x} cy={y} r={9} />
          <circle className="shine" cx={x - 3} cy={y - 3} r={2.4} />
        </g>
      </g>
    </Link>
  );
}

function Side({ app, edge, shade }: { app: App; edge: Point[]; shade: string }) {
  return stripes(app.recent).map(({ top, bottom, className }) => {
    const upper = edge.map(([x, y]): Point => [x, y + top]);
    const lower = edge.toReversed().map(([x, y]): Point => [x, y + bottom]);
    return <path key={top} className={`${className} ${shade}`} d={toPath([...upper, ...lower])} />;
  });
}

function SliceName({ name, middle }: { name: string; middle: number }) {
  const across = Math.cos(middle);
  const [x, y] = pointAt(middle, 1.36, Math.sin(middle) > 0 ? HEIGHT + 16 : 6);
  const anchor = Math.abs(across) < 0.3 ? "middle" : across > 0 ? "start" : "end";
  return (
    <text className="cake-name" x={x.toFixed(0)} y={y.toFixed(0)} textAnchor={anchor}>
      {name.length > LONGEST_NAME ? `${name.slice(0, LONGEST_NAME - 1)}…` : name}
    </text>
  );
}
