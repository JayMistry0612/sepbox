export function formatTimestampMs(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "--:--:--.---";
  }
  const hh = String(date.getHours()).padStart(2, "0");
  const mm = String(date.getMinutes()).padStart(2, "0");
  const ss = String(date.getSeconds()).padStart(2, "0");
  const ms = String(date.getMilliseconds()).padStart(3, "0");
  return `${hh}:${mm}:${ss}.${ms}`;
}

export function getSepProtocolLabel(path: string): string | null {
  if (path.startsWith("/.well-known/stellar.toml")) return "SEP-1";
  if (path.startsWith("/auth")) return "SEP-10";
  if (path.startsWith("/sep12")) return "SEP-12";
  if (path.startsWith("/sep24")) return "SEP-24";
  if (path.startsWith("/sep38")) return "SEP-38";
  if (path.startsWith("/health") || path.startsWith("/ready")) return "SYS";
  return null;
}

export function getStatusColorClass(code: number): string {
  if (code >= 200 && code < 300) return "text-status-2xx";
  if (code >= 400 && code < 500) return "text-status-4xx";
  return "text-status-5xx";
}
