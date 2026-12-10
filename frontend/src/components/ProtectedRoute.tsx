import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../features/auth/context";
import type { Role } from "../services/auth";

/**
 * Exige sesión iniciada. Con `roles`, además exige uno de esos roles (el administrador siempre pasa).
 * Es solo protección de interfaz: los permisos reales los valida el backend.
 */
export default function ProtectedRoute({ roles }: { roles?: Role[] }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) return <p role="status" className="p-8 text-slate-500 dark:text-slate-400">Verificando sesión…</p>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (roles && user.role !== "admin" && !roles.includes(user.role)) {
    return (
      <section role="alert">
        <h2 className="mb-2 text-2xl font-semibold">Acceso denegado</h2>
        <p className="text-slate-500 dark:text-slate-400">No tienes permisos para ver esta sección.</p>
      </section>
    );
  }
  return <Outlet />;
}
