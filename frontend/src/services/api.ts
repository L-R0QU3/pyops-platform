import { apiFetch } from "./http";

export interface HealthResponse {
  status: string;
  database: string;
  environment: string;
}

export const getHealth = () => apiFetch<HealthResponse>("/health");
