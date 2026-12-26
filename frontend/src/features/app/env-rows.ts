export interface EnvRow {
  id: number;
  name: string;
  value: string;
  /** Saved before, so the name cannot change. */
  isSaved: boolean;
}

export type Env = Record<string, string | null>;

export const toRows = (env: Env): EnvRow[] =>
  Object.keys(env)
    .sort()
    .map((name, id) => ({ id, name, value: env[name] ?? "", isSaved: true }));

/** Adds pasted variables. Names that are there already get the new value. */
export function mergeRows(rows: EnvRow[], pasted: Record<string, string>): EnvRow[] {
  const known = new Set(rows.map((row) => row.name));
  const merged = rows.map((row) => ({ ...row, value: pasted[row.name] ?? row.value }));
  let id = nextId(rows);
  for (const [name, value] of Object.entries(pasted)) {
    if (!known.has(name)) merged.push({ id: id++, name, value, isSaved: false });
  }
  return merged;
}

export const nextId = (rows: EnvRow[]) => Math.max(-1, ...rows.map((row) => row.id)) + 1;

/** What to send to the server, or null if nothing changed. */
export function changesFrom(env: Env, rows: EnvRow[]) {
  const next = new Map<string, string>();
  for (const { name: raw, value } of rows) {
    const name = raw.trim();
    if (!name && !value) continue;
    if (!name) throw new Error("Every value needs a name.");
    if (next.has(name)) throw new Error(`${name} is listed twice.`);
    next.set(name, value);
  }
  const set = Object.fromEntries([...next].filter(([name, value]) => env[name] !== value));
  const unset = Object.keys(env).filter((name) => !next.has(name));
  return Object.keys(set).length || unset.length ? { set, unset } : null;
}
