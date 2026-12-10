import { apiFetch } from "./http";

export type MonitorStatus = "ONLINE" | "OFFLINE" | "WARNING" | "UNKNOWN";

export interface DashboardSummary {
  generated_at: string;
  window_hours: number;
  totals: {
    assets: number;
    monitors: number;
    monitors_disabled: number;
    monitors_online: number;
    monitors_offline: number;
    monitors_warning: number;
    monitors_unknown: number;
    checks_total: number;
    checks_24h: number;
    incidents_24h: number;
    alerts_unread: number;
  };
  availability_percent: number | null;
  availability_series: { hour: string; checks: number; availability_percent: number | null }[];
  recent_events: {
    id: number;
    monitor_id: number | null;
    monitor_name: string | null;
    event_type: string;
    previous_status: string | null;
    new_status: string | null;
    message: string;
    created_at: string;
  }[];
  latest_checks: {
    id: number;
    monitor_id: number;
    monitor_name: string;
    status: MonitorStatus;
    http_status: number | null;
    response_time_ms: number | null;
    error_message: string | null;
    checked_at: string;
  }[];
  monitors: {
    id: number;
    name: string;
    check_type: string;
    current_status: MonitorStatus;
    is_enabled: boolean;
    last_checked_at: string | null;
  }[];
}

export const getDashboardSummary = () => apiFetch<DashboardSummary>("/dashboard/summary");
