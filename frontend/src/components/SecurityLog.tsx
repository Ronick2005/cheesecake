import type { Schemas } from "../api/client";
import { Ago } from "./Ago";

interface Props {
  events: Schemas["SecurityEvent"][];
  showUser?: boolean;
  empty: string;
}

export function SecurityLog({ events, showUser, empty }: Props) {
  return (
    <div className="sheet">
      {!events.length && <p className="soft nothing-yet">{empty}</p>}
      {events.map((event, index) => (
        <div className="log" key={`${event.at}-${index}`}>
          <span className="soft">
            <Ago at={event.at} />
          </span>
          <div>
            {showUser && <strong>{event.user}: </strong>}
            <span className={event.serious ? "serious" : undefined}>{event.text}</span>
            <div className="soft small">
              {[event.device, event.address].filter(Boolean).join(", ")}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
