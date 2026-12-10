import { apiFetch } from "./http";

export type AssetStatus = "active" | "in_repair" | "retired";

export interface Asset {
  id: number;
  name: string;
  inventory_code: string;
  asset_type: string;
  manufacturer: string | null;
  model: string | null;
  serial_number: string | null;
  ip_address: string | null;
  operating_system: string | null;
  location: string | null;
  responsible: string | null;
  status: AssetStatus;
  acquisition_date: string | null;
  warranty_until: string | null;
  notes: string | null;
  is_archived: boolean;
  created_by: number | null;
  created_at: string;
  updated_at: string;
}

export interface AssetPage {
  items: Asset[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export type SortField = "name" | "inventory_code" | "asset_type" | "status" | "created_at";

export interface AssetListParams {
  q?: string;
  asset_type?: string;
  status?: AssetStatus | "";
  archived?: boolean;
  sort?: SortField;
  order?: "asc" | "desc";
  page: number;
  page_size: number;
}

/** Campos editables (los que envía el formulario). */
export interface AssetInput {
  name: string;
  inventory_code: string;
  asset_type: string;
  manufacturer: string | null;
  model: string | null;
  serial_number: string | null;
  ip_address: string | null;
  operating_system: string | null;
  location: string | null;
  responsible: string | null;
  status: AssetStatus;
  acquisition_date: string | null;
  warranty_until: string | null;
  notes: string | null;
}

export interface AssetHistoryEntry {
  id: number;
  action: string;
  user_id: number | null;
  user_name: string | null;
  details: { changes?: Record<string, { from: unknown; to: unknown }>; [k: string]: unknown } | null;
  created_at: string;
}

export const STATUS_LABELS: Record<AssetStatus, string> = {
  active: "Activo",
  in_repair: "En reparación",
  retired: "Retirado",
};

export function listAssets(p: AssetListParams) {
  const qs = new URLSearchParams({ page: String(p.page), page_size: String(p.page_size) });
  if (p.q) qs.set("q", p.q);
  if (p.asset_type) qs.set("asset_type", p.asset_type);
  if (p.status) qs.set("status", p.status);
  if (p.archived) qs.set("archived", "true");
  if (p.sort) qs.set("sort", p.sort);
  if (p.order) qs.set("order", p.order);
  return apiFetch<AssetPage>(`/assets?${qs}`);
}

export const listAssetTypes = () => apiFetch<string[]>("/assets/types");
export const getAsset = (id: number) => apiFetch<Asset>(`/assets/${id}`);
export const getAssetHistory = (id: number) => apiFetch<AssetHistoryEntry[]>(`/assets/${id}/history`);
export const createAsset = (data: AssetInput) => apiFetch<Asset>("/assets", { method: "POST", json: data });
export const updateAsset = (id: number, data: Partial<AssetInput>) =>
  apiFetch<Asset>(`/assets/${id}`, { method: "PATCH", json: data });
export const archiveAsset = (id: number) => apiFetch<Asset>(`/assets/${id}`, { method: "DELETE" });
export const restoreAsset = (id: number) => apiFetch<Asset>(`/assets/${id}/restore`, { method: "POST" });
