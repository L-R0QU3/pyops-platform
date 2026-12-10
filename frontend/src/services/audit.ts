import { apiFetch } from "./http";
import { rangeSince, type RangePreset } from "./incidents";
import type { Page } from "./monitors";

export interface AuditEntry {
  id: number;
  created_at: string;
  user_id: number | null;
  user_name: string | null; // null = acción del sistema
  user_email: string | null;
  action: string;
  action_label: string;
  entity_type: string | null;
  entity_id: string | null;
  details: Record<string, unknown> | null;
}

export interface AuditFilters {
  actions: { value: string; label: string }[];
  entity_types: string[];
}

export interface AuditListParams {
  actor: string; // "" = todos, "system" = solo sistema, o el id de un usuario
  action: string;
  entity_type: string;
  range: RangePreset;
  page: number;
  page_size: number;
}

export function listAudit(p: AuditListParams) {
  const qs = new URLSearchParams({ page: String(p.page), page_size: String(p.page_size) });
  if (p.actor === "system") qs.set("system", "true");
  else if (p.actor) qs.set("user_id", p.actor);
  if (p.action) qs.set("action", p.action);
  if (p.entity_type) qs.set("entity_type", p.entity_type);
  const since = rangeSince(p.range);
  if (since) qs.set("since", since);
  return apiFetch<Page<AuditEntry>>(`/audit?${qs}`);
}

export const getAuditFilters = () => apiFetch<AuditFilters>("/audit/filters");
