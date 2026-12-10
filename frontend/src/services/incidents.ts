import { apiFetch } from "./http";
import type { MonitorStatus, Page } from "./monitors";

export type Severity = "INFO" | "WARNING" | "CRITICAL";
export type EventType = "WENT_OFFLINE" | "WENT_ONLINE" | "WARNING_DETECTED" | "EXECUTION_ERROR";
export type RangePreset = "1h" | "24h" | "7d" | "30d" | "all";

export interface IncidentEvent {
  id: number;
  monitor_id: number | null;
  monitor_name: string | null;
  event_type: EventType;
  previous_status: MonitorStatus | null;
  new_status: MonitorStatus | null;
  message: string;
  created_at: string;
}

export interface Alert {
  id: number;
  monitor_id: number | null;
  monitor_name: string | null;
  event_id: number | null;
  severity: Severity;
  title: string;
  description: string | null;
  is_read: boolean;
  created_at: string;
}

export interface HistoryEntry {
  id: number;
  monitor_id: number;
  monitor_name: string;
  status: MonitorStatus;
  http_status: number | null;
  response_time_ms: number | null;
  duration_ms: number | null;
  error_message: string | null;
  checked_at: string;
}

export const EVENT_LABELS: Record<EventType, string> = {
  WENT_OFFLINE: "Servicio caído",
  WENT_ONLINE: "Servicio recuperado",
  WARNING_DETECTED: "Advertencia",
  EXECUTION_ERROR: "Error de ejecución",
};

export const RANGE_LABELS: Record<RangePreset, string> = {
  "1h": "Última hora",
  "24h": "Últimas 24 horas",
  "7d": "Últimos 7 días",
  "30d": "Últimos 30 días",
  all: "Todo el historial",
};

const RANGE_MS: Record<Exclude<RangePreset, "all">, number> = {
  "1h": 3_600_000,
  "24h": 86_400_000,
  "7d": 7 * 86_400_000,
  "30d": 30 * 86_400_000,
};

/** Se calcula en cada petición, así «últimas 24 horas» siempre es relativo a ahora. */
export function rangeSince(range: RangePreset): string | undefined {
  return range === "all" ? undefined : new Date(Date.now() - RANGE_MS[range]).toISOString();
}

function query(params: Record<string, string | number | boolean | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") qs.set(k, String(v));
  return qs.toString();
}

export interface EventListParams { monitor_id?: string; event_type?: EventType | ""; range: RangePreset; page: number; page_size: number }
export const listEvents = (p: EventListParams) =>
  apiFetch<Page<IncidentEvent>>(`/events?${query({ monitor_id: p.monitor_id, event_type: p.event_type, since: rangeSince(p.range), page: p.page, page_size: p.page_size })}`);

export interface AlertListParams { read: "" | "unread" | "read"; severity?: Severity | ""; monitor_id?: string; page: number; page_size: number }
export const listAlerts = (p: AlertListParams) =>
  apiFetch<Page<Alert>>(`/alerts?${query({ unread: p.read === "" ? undefined : p.read === "unread", severity: p.severity, monitor_id: p.monitor_id, page: p.page, page_size: p.page_size })}`);

export const getUnreadCount = () => apiFetch<{ unread: number }>("/alerts/unread-count");
export const setAlertRead = (id: number, is_read: boolean) => apiFetch<Alert>(`/alerts/${id}`, { method: "PATCH", json: { is_read } });
export const markAllRead = (p: { severity?: Severity | ""; monitor_id?: string }) =>
  apiFetch<{ updated: number }>(`/alerts/mark-all-read?${query({ severity: p.severity, monitor_id: p.monitor_id })}`, { method: "POST" });

export interface HistoryListParams { monitor_id?: string; status?: MonitorStatus | ""; range: RangePreset; page: number; page_size: number }
export const listHistory = (p: HistoryListParams) =>
  apiFetch<Page<HistoryEntry>>(`/history?${query({ monitor_id: p.monitor_id, status: p.status, since: rangeSince(p.range), page: p.page, page_size: p.page_size })}`);
