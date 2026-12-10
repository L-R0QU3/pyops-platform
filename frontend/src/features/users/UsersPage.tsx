import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import ConfirmDialog from "../../components/ConfirmDialog";
import EmptyState from "../../components/EmptyState";
import { useAuth } from "../auth/context";
import { ROLE_LABELS, type User } from "../../services/auth";
import { listUsers, updateUser } from "../../services/users";
import UserFormDialog from "./UserFormDialog";

export default function UsersPage() {
  const { user: me } = useAuth();
  const qc = useQueryClient();
  const { data, isPending, error, refetch } = useQuery({ queryKey: ["users"], queryFn: listUsers });
  const [form, setForm] = useState<{ user: User | null } | null>(null);
  const [toDeactivate, setToDeactivate] = useState<User | null>(null);

  const toggle = useMutation({
    mutationFn: (u: User) => updateUser(u.id, { is_active: !u.is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
    onSettled: () => setToDeactivate(null),
  });

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-semibold">Usuarios</h2>
        <button type="button" onClick={() => setForm({ user: null })} className="flex items-center gap-1 rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-2 text-sm text-white">
          <UserPlus size={16} /> Nuevo usuario
        </button>
      </div>

      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando usuarios…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudieron cargar los usuarios: {error.message}
          <button type="button" onClick={() => refetch()} className="ml-3 underline">Reintentar</button>
        </div>
      )}
      {toggle.error && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{toggle.error.message}</p>}

      {data && data.length === 0 && <EmptyState title="No hay usuarios" />}
      {data && data.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400">
              <tr><th className="p-3">Nombre</th><th>Correo</th><th>Rol</th><th>Estado</th><th className="pr-3 text-right">Acciones</th></tr>
            </thead>
            <tbody className="divide-y">
              {data.map((u) => {
                const isSelf = u.id === me?.id;
                return (
                  <tr key={u.id}>
                    <td className="p-3">{u.full_name}{isSelf && <span className="ml-1 text-xs text-slate-400 dark:text-slate-500">(tú)</span>}</td>
                    <td>{u.email}</td>
                    <td>{ROLE_LABELS[u.role]}</td>
                    <td>
                      <span className={`rounded px-2 py-0.5 text-xs font-medium ${u.is_active ? "bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-300" : "bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300"}`}>
                        {u.is_active ? "Activo" : "Inactivo"}
                      </span>
                    </td>
                    <td className="space-x-2 pr-3 text-right">
                      <button type="button" aria-label={`Editar ${u.full_name}`} onClick={() => setForm({ user: u })} className="underline">Editar</button>
                      {u.is_active ? (
                        <button type="button" aria-label={`Desactivar ${u.full_name}`} disabled={isSelf} onClick={() => setToDeactivate(u)} className="text-red-600 dark:text-red-400 underline disabled:text-slate-300 dark:disabled:text-slate-600 disabled:no-underline">Desactivar</button>
                      ) : (
                        <button type="button" aria-label={`Activar ${u.full_name}`} onClick={() => toggle.mutate(u)} className="underline">Activar</button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {form && <UserFormDialog user={form.user} isSelf={form.user?.id === me?.id} onClose={() => setForm(null)} />}
      {toDeactivate && (
        <ConfirmDialog title="Desactivar usuario" confirmLabel="Desactivar" busy={toggle.isPending} onCancel={() => setToDeactivate(null)} onConfirm={() => toggle.mutate(toDeactivate)}>
          {toDeactivate.full_name} ({toDeactivate.email}) perderá el acceso de inmediato. Podrás reactivarlo después.
        </ConfirmDialog>
      )}
    </section>
  );
}
