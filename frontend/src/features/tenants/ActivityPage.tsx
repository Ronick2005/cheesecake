import { useQuery } from "@tanstack/react-query";
import type { Schemas } from "../../api/client";
import { activityQuery } from "../../api/queries";
import { Ago } from "../../components/Ago";
import { Frame, PageHead } from "../../components/Frame";
import { QueryState } from "../../components/QueryState";
import { useTenant } from "../../session/context";

export function ActivityPage() {
  const tenant = useTenant();
  const events = useQuery(activityQuery(tenant.slug));
  return (
    <Frame title="Activity">
      <PageHead title="Activity" />
      <QueryState query={events}>
        {(list) => (
          <div className="sheet">
            {list.map((event, index) => (
              <Event key={list.length - index} event={event} />
            ))}
          </div>
        )}
      </QueryState>
    </Frame>
  );
}

function Event({ event: { user, app, text, at } }: { event: Schemas["Event"] }) {
  return (
    <div className="log">
      <span className="soft">
        <Ago at={at} />
      </span>
      <span>
        <strong>{user}</strong> {text.charAt(0).toLowerCase() + text.slice(1)}
        {app && (
          <>
            {/deploy/i.test(text) ? " of " : " on "}
            <strong>{app}</strong>
          </>
        )}
      </span>
    </div>
  );
}
