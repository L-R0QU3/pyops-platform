import { apiFetch } from "./http";
import type { MonitorStatus } from "./dashboard";

export type { MonitorStatus };
export type CheckType = "http" | "https" | "tcp";

export interface Monitor {
  id: number;
  name: string;
  check_type: CheckType;
  target: string;
  port: number | null;
  interval_seconds: number;
  timeout_seconds: number;
  warning_threshold_ms: number | null;
  current_status: MonitorStatus;
  last_checked_at: string | null;
  next_check_at: string | null;
  is_enabled: boolean;
  is_archived: boolean;
  asset_id: number | null;
  asset_name: string | null;
  created_by: number | null;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface CheckResult {
  id: number;
  monitor_id: number;
  status: MonitorStatus;
  http_status: number | null;
  response_time_ms: number | null;
  duration_ms: number | null;
  error_message: string | null;
  details: Record<string, unknown> | null;
  checked_at: string;
}

export interface MonitorStats {
  window_hours: number;
  checks: number;
  availability_percent: number | null;
  avg_response_ms: number | null;
}

export interface CheckNowResponse {
  monitor: Monitor;
  result: CheckResult;
}

export interface MonitorInput {
  name: string;
  check_type: CheckType;
  target: string;
  port: number | null;
  interval_seconds: number;
  timeout_seconds: number;
  warning_threshold_ms: number | null;
  is_enabled: boolean;
  asset_id: number | null;
}

export interface MonitorListParams {
  q?: string;
  check_type?: CheckType | "";
  status?: MonitorStatus | "";
  enabled?: "" | "true" | "false";
  archived?: boolean;
  page: number;
  page_size: number;
}

export const CHECK_TYPE_LABELS: Record<CheckType, string> = { http: "HTTP", https: "HTTPS", tcp: "TCP" };

export function listMonitors(p: MonitorListParams) {
  const qs = new URLSearchParams({ page: String(p.page), page_size: String(p.page_size) });
  if (p.q) qs.set("q", p.q);
  if (p.check_type) qs.set("check_type", p.check_type);
  if (p.status) qs.set("status", p.status);
  if (p.enabled) qs.set("enabled", p.enabled);
  if (p.archived) qs.set("archived", "true");
  return apiFetch<Page<Monitor>>(`/monitors?${qs}`);
}

export const getMonitor = (id: number) => apiFetch<Monitor>(`/monitors/${id}`);
export const getMonitorStats = (id: number) => apiFetch<MonitorStats>(`/monitors/${id}/stats`);
export function getMonitorHistory(id: number, p: { page: number; page_size: number; status?: MonitorStatus | "" }) {
  const qs = new URLSearchParams({ page: String(p.page), page_size: String(p.page_size) });
  if (p.status) qs.set("status", p.status);
  return apiFetch<Page<CheckResult>>(`/monitors/${id}/history?${qs}`);
}
export const createMonitor = (data: MonitorInput) => apiFetch<Monitor>("/monitors", { method: "POST", json: data });
export const updateMonitor = (id: number, data: Partial<MonitorInput>) =>
  apiFetch<Monitor>(`/monitors/${id}`, { method: "PATCH", json: data });
export const archiveMonitor = (id: number) => apiFetch<Monitor>(`/monitors/${id}`, { method: "DELETE" });
export const restoreMonitor = (id: number) => apiFetch<Monitor>(`/monitors/${id}/restore`, { method: "POST" });
export const checkNow = (id: number) => apiFetch<CheckNowResponse>(`/monitors/${id}/check`, { method: "POST" });
