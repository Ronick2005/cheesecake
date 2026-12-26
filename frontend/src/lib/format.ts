export const GIGABYTE = 2 ** 30;
const MEGABYTE = 2 ** 20;

export function formatSize(bytes: number): string {
  if (bytes >= MEGABYTE) return `${(bytes / MEGABYTE).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export const formatGigabytes = (bytes: number) => `${(bytes / GIGABYTE).toFixed(1)} GB`;

/** Never rounds up to 100%: that would hide a short outage. */
export function formatPercent(share: number | null): string {
  if (share === null) return "";
  return `${share >= 0.9995 ? "100" : (Math.floor(share * 1000) / 10).toFixed(1)}%`;
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return "";
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`;
}

export function formatAge(timestamp: number, now = Date.now() / 1000): string {
  const age = now - timestamp;
  if (age < 60) return "just now";
  if (age < 3600) return `${Math.floor(age / 60)} min ago`;
  if (age < 86400) return `${Math.floor(age / 3600)} h ago`;
  return new Date(timestamp * 1000).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

export const aOrAn = (role: string) => (role === "owner" ? "an" : "a");

export const plural = (count: number, one: string, many = `${one}s`) =>
  `${count} ${count === 1 ? one : many}`;

export const slugify = (text: string) =>
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^[^a-z]+|-+$/g, "");
