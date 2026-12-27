import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

interface Props<T> {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}

/** Shows data once it is there. A failed refresh keeps showing the last answer. */
export function QueryState<T>({ query, children }: Props<T>) {
  if (query.data !== undefined) return children(query.data);
  if (query.error) {
    return (
      <div role="alert" className="cell">
        <p className="error">{query.error.message}</p>
        <button onClick={() => void query.refetch()}>Try Again</button>
      </div>
    );
  }
  return null; // answers arrive within a moment, so a spinner would only flicker
}
