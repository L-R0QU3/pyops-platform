import { apiFetch } from "./http";

export type Role = "admin" | "technician" | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export const ROLE_LABELS: Record<Role, string> = {
  admin: "Administrador",
  technician: "Técnico",
  viewer: "Consulta",
};

export const loginRequest = (email: string, password: string) =>
  apiFetch<TokenResponse>("/auth/login", { method: "POST", json: { email, password } });

export const getMe = () => apiFetch<User>("/auth/me");

/** Revoca el token actual en el servidor (deja de servir aunque no haya expirado). */
export const logoutRequest = () => apiFetch<void>("/auth/logout", { method: "POST" });
