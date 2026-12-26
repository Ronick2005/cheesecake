const NAME = /^[A-Za-z_][A-Za-z0-9_]*$/;

/** KEY=value lines, as in a .env file. Quotes, comments and "export" are understood. */
export function parseEnv(text: string): Record<string, string> {
  const env: Record<string, string> = {};
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim().replace(/^export\s+/, "");
    if (!line || line.startsWith("#")) continue;
    const equals = line.indexOf("=");
    const name = line.slice(0, Math.max(equals, 0)).trim();
    if (!NAME.test(name)) throw new Error(`This line is not NAME=value: ${line.slice(0, 60)}`);
    const value = line.slice(equals + 1).trim();
    const quoted = /^(["'])(.*)\1(\s+#.*)?$/.exec(value);
    env[name] = quoted?.[2] ?? value.replace(/\s+#.*$/, "");
  }
  return env;
}
