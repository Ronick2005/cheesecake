import { formatAge } from "../lib/format";

export function Ago({ at }: { at: number }) {
  const date = new Date(at * 1000);
  return (
    <time dateTime={date.toISOString()} title={date.toLocaleString()}>
      {formatAge(at)}
    </time>
  );
}
