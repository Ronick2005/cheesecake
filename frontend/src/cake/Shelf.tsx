import type { MouseEvent } from "react";
import { Link, useNavigate } from "react-router";
import type { App } from "../api/client";
import { Status } from "../components/Status";
import { columns } from "./geometry";
import { FREE, slabOf, type Kind, type SlabLook } from "./look";
import { Slab } from "./Slab";
import { useShelf } from "./useShelf";

interface Props {
  apps: App[];
  capacity: number;
}

/** The tenant's cake, cut into slabs that stand next to each other. One slab per app. */
export function Shelf({ apps, capacity }: Props) {
  const navigate = useNavigate();
  const places = columns(apps, capacity).map((app) => ({ app, look: app ? slabOf(app) : FREE }));
  const { frame, shelf, isFlat, handlers, slabAt, pull } = useShelf(places.map((p) => p.look));

  /** People click on what they see, and that can be the side of the slab next to this column. */
  const onClick = (event: MouseEvent) => {
    const app = places[slabAt(event)]?.app;
    const isPlain = !(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey);
    if (!app || !isPlain || !event.detail) return;
    event.preventDefault();
    void navigate(`/apps/${app.name}`);
  };
  return (
    <div className={`shelf ${isFlat ? "flat" : ""}`} ref={frame}>
      <div className="shelf-scroll" ref={shelf} {...handlers} onClickCapture={onClick}>
        <div className="floor" role="group" aria-label="Your apps, one slab each">
          {places.map(({ app, look }, index) =>
            app ? (
              <Link
                key={app.name}
                to={`/apps/${app.name}`}
                className="place"
                aria-label={`${app.name}, ${app.status}`}
                onFocus={(event) => event.currentTarget.matches(":focus-visible") && pull(index)}
                onBlur={() => pull(-1)}
              >
                <span className="place-name">
                  <strong className="clip">{app.name}</strong>
                  <Status value={app.status} />
                </span>
                {isFlat && <Slab look={look} />}
              </Link>
            ) : (
              <span key={index} className="place">
                {isFlat && <Slab look={look} />}
              </span>
            ),
          )}
        </div>
      </div>
    </div>
  );
}

const SAMPLE = [2, 4, 1, 3, 5, 2, 3].map((kept): SlabLook => {
  const below = Array.from({ length: kept }, (_, i): Kind => (i % 2 ? "custard" : "cream"));
  return { layers: ["live", ...below], isBusy: false };
});

/** The same shelf as a picture, for pages without apps. */
export function ShelfPicture() {
  const { frame, shelf, isFlat, handlers } = useShelf(SAMPLE);
  return (
    <div className={`shelf picture ${isFlat ? "flat" : ""}`} ref={frame} aria-hidden="true">
      <div className="shelf-scroll" ref={shelf} {...handlers}>
        <div className="floor">
          {SAMPLE.map((look, index) => (
            <span key={index} className="place">
              {isFlat && <Slab look={look} />}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
