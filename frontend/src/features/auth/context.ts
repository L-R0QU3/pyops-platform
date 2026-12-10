import { createContext, useContext } from "react";
import type { User } from "../../services/auth";

export interface AuthState {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Sustituye el token (p. ej. tras cambiar la contraseña) y el usuario, sin pasar por el login. */
  setSession: (token: string, user: User) => void;
  /** Actualiza los datos del usuario en memoria (p. ej. tras editar el perfil). */
  updateUser: (user: User) => void;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth debe usarse dentro de <AuthProvider>");
  return ctx;
}
