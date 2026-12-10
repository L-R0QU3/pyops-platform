import { apiFetch } from "./http";
import type { Page } from "./monitors";

export interface DemoRequestInput {
  name: string;
  email: string;
  company?: string;
  message: string;
  website?: string; // trampa para bots: siempre vacío desde la landing
}

export interface DemoRequest {
  id: number;
  name: string;
  email: string;
  company: string | null;
  message: string;
  ip_address: string | null;
  is_handled: boolean;
  handled_at: string | null;
  created_at: string;
}

export type DemoRequestPage = Page<DemoRequest> & { pending: number };

/** Público: no requiere sesión. */
export const sendDemoRequest = (data: DemoRequestInput) =>
  apiFetch<{ message: string }>("/demo-requests", { method: "POST", json: data });

export function listDemoRequests(p: { status: "" | "pending" | "handled"; page: number; page_size: number }) {
  const qs = new URLSearchParams({ page: String(p.page), page_size: String(p.page_size) });
  if (p.status) qs.set("handled", String(p.status === "handled"));
  return apiFetch<DemoRequestPage>(`/demo-requests?${qs}`);
}

export const setDemoRequestHandled = (id: number, is_handled: boolean) =>
  apiFetch<DemoRequest>(`/demo-requests/${id}`, { method: "PATCH", json: { is_handled } });
