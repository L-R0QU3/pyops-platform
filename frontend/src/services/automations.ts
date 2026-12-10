import { apiFetch } from "./http";
import type { Page } from "./monitors";

export type RunStatus = "OK" | "WARNING" | "ERROR";
export type ConfigValue = number | boolean;

export interface AutomationTask {
  id: number;
  name: string;
  description: string | null;
  task_type: string;
  task_type_label: string;
  frequency_seconds: number;
  frequency_min: number;
  frequency_max: number;
  is_enabled: boolean;
  is_running: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
  last_result: RunStatus | null;
  last_message: string | null;
  config: Record<string, ConfigValue>;
  can_delete: boolean;
  created_at: string;
  updated_at: string;
}

export interface TaskField {
  key: string;
  label: string;
  kind: "int" | "bool";
  default: ConfigValue;
  min: number | null;
  max: number | null;
  help: string;
}

/** Catálogo cerrado de operaciones: el formulario se construye a partir de esto. */
export interface TaskType {
  task_type: string;
  label: string;
  description: string;
  singleton: boolean;
  default_frequency: number;
  min_frequency: number;
  max_frequency: number;
  fields: TaskField[];
  default_config: Record<string, ConfigValue>;
}

export interface AutomationRun {
  id: number;
  task_id: number | null;
  task_name: string;
  task_type: string;
  trigger: "schedule" | "manual";
  triggered_by: number | null;
  triggered_by_name: string | null;
  status: RunStatus;
  message: string | null;
  details: Record<string, unknown> | null;
  started_at: string;
  finished_at: string;
  duration_ms: number | null;
}

export interface TaskCreateInput {
  name: string;
  description: string | null;
  task_type: string;
  frequency_seconds: number;
  is_enabled: boolean;
  config: Record<string, ConfigValue>;
}

export interface TaskUpdateInput {
  name?: string;
  description?: string | null;
  frequency_seconds?: number;
  is_enabled?: boolean;
  config?: Record<string, ConfigValue>;
}

export interface RunListParams {
  task_id?: string;
  status?: RunStatus | "";
  trigger?: "schedule" | "manual" | "";
  page: number;
  page_size: number;
}

export const listTasks = () => apiFetch<AutomationTask[]>("/automations");
export const listTaskTypes = () => apiFetch<TaskType[]>("/automations/types");
export const createTask = (data: TaskCreateInput) => apiFetch<AutomationTask>("/automations", { method: "POST", json: data });
export const updateTask = (id: number, data: TaskUpdateInput) => apiFetch<AutomationTask>(`/automations/${id}`, { method: "PATCH", json: data });
export const deleteTask = (id: number) => apiFetch<void>(`/automations/${id}`, { method: "DELETE" });
export const runTask = (id: number) => apiFetch<{ task: AutomationTask; run: AutomationRun }>(`/automations/${id}/run`, { method: "POST" });

export function listRuns(p: RunListParams) {
  const qs = new URLSearchParams({ page: String(p.page), page_size: String(p.page_size) });
  if (p.task_id) qs.set("task_id", p.task_id);
  if (p.status) qs.set("status", p.status);
  if (p.trigger) qs.set("trigger", p.trigger);
  return apiFetch<Page<AutomationRun>>(`/automations/runs?${qs}`);
}
