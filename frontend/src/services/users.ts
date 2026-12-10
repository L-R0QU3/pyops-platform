import { apiFetch } from "./http";
import type { Role, User } from "./auth";

export interface UserCreateInput {
  email: string;
  full_name: string;
  password: string;
  role: Role;
}

export interface UserUpdateInput {
  full_name?: string;
  role?: Role;
  is_active?: boolean;
  password?: string;
}

export const listUsers = () => apiFetch<User[]>("/users");
export const createUser = (data: UserCreateInput) => apiFetch<User>("/users", { method: "POST", json: data });
export const updateUser = (id: number, data: UserUpdateInput) =>
  apiFetch<User>(`/users/${id}`, { method: "PATCH", json: data });
