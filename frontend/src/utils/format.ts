export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "medium" });
}

export function formatHour(iso: string): string {
  return new Date(iso).toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });
}

export function formatPercent(value: number | null): string {
  return value === null ? "—" : `${value.toLocaleString("es-CL", { maximumFractionDigits: 2 })} %`;
}

export function formatInterval(seconds: number): string {
  if (seconds < 60) return `${seconds} s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  return `${Math.round(seconds / 3600)} h`;
}

export function formatMs(ms: number | null | undefined): string {
  return ms === null || ms === undefined ? "—" : `${Math.round(ms)} ms`;
}

export function formatFrequency(seconds: number): string {
  if (seconds % 86400 === 0) return `cada ${seconds / 86400} d`;
  if (seconds % 3600 === 0) return `cada ${seconds / 3600} h`;
  if (seconds % 60 === 0) return `cada ${seconds / 60} min`;
  return `cada ${seconds} s`;
}
