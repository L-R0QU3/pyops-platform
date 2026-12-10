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

/** Perfil propio: solo el nombre (correo, rol y estado los gestiona un administrador). */
export const updateProfile = (full_name: string) => apiFetch<User>("/auth/me", { method: "PATCH", json: { full_name } });

/** Cambia la contraseña propia. El servidor cierra todas las sesiones y devuelve un token nuevo para esta. */
export const changePassword = (current_password: string, new_password: string) =>
  apiFetch<TokenResponse>("/auth/me/password", { method: "POST", json: { current_password, new_password } });

/** Misma regla que el backend (`validate_password_strength`). Devuelve el mensaje de error o null. */
export function passwordProblem(value: string): string | null {
  if (value.length < 10) return "Debe tener al menos 10 caracteres";
  if (value.toLowerCase() === value || value.toUpperCase() === value || !/\d/.test(value))
    return "Debe combinar mayúsculas, minúsculas y números";
  return null;
}

/** Revoca el token actual en el servidor (deja de servir aunque no haya expirado). */
export const logoutRequest = () => apiFetch<void>("/auth/logout", { method: "POST" });
