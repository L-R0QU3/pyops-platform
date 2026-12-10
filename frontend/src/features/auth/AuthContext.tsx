import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { setUnauthorizedHandler, tokenStore } from "../../services/http";
import { getMe, loginRequest, logoutRequest, type User } from "../../services/auth";
import { AuthContext } from "./context";

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  // Solo hay que verificar la sesión al arrancar si existe un token guardado.
  const [isLoading, setIsLoading] = useState<boolean>(() => tokenStore.get() !== null);

  // Cierre local: borra token, usuario y caché. Se usa también cuando la API responde 401 (token ya inválido).
  const clearSession = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    queryClient.clear(); // no dejar datos del usuario anterior en caché
  }, [queryClient]);

  // Cierre de sesión pedido por el usuario: revoca el token en el servidor y luego cierra localmente.
  // Si el servidor no responde, la sesión local se cierra igual (el token caducará por sí solo).
  const logout = useCallback(async () => {
    if (tokenStore.get() !== null) {
      try {
        await logoutRequest();
      } catch {
        /* sin red o token ya inválido: se cierra igualmente en local */
      }
    }
    clearSession();
  }, [clearSession]);

  useEffect(() => {
    setUnauthorizedHandler(clearSession);
    return () => setUnauthorizedHandler(null);
  }, [clearSession]);

  useEffect(() => {
    if (tokenStore.get() === null) return;
    let cancelled = false;
    getMe()
      .then((u) => !cancelled && setUser(u))
      .catch(() => tokenStore.clear())
      .finally(() => !cancelled && setIsLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const data = await loginRequest(email, password);
    tokenStore.set(data.access_token);
    setUser(data.user);
  }, []);

  const setSession = useCallback((token: string, u: User) => {
    tokenStore.set(token);
    setUser(u);
  }, []);
  const updateUser = useCallback((u: User) => setUser(u), []);

  const value = useMemo(
    () => ({ user, isLoading, login, logout, setSession, updateUser }),
    [user, isLoading, login, logout, setSession, updateUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
