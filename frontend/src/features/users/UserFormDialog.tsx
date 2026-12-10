import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ROLE_LABELS, type Role, type User } from "../../services/auth";
import { createUser, updateUser } from "../../services/users";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const ROLES = Object.keys(ROLE_LABELS) as Role[];

interface Props {
  user: User | null; // null = crear
  isSelf: boolean;
  onClose: () => void;
}

export default function UserFormDialog({ user, isSelf, onClose }: Props) {
  const qc = useQueryClient();
  const editing = user !== null;
  const [email, setEmail] = useState(user?.email ?? "");
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [role, setRole] = useState<Role>(user?.role ?? "viewer");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});

  const mutation = useMutation({
    mutationFn: () =>
      editing
        ? updateUser(user.id, {
            full_name: fullName.trim(),
            ...(isSelf ? {} : { role }),
            ...(password ? { password } : {}),
          })
        : createUser({ email: email.trim(), full_name: fullName.trim(), password, role }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["users"] });
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    // Validación mínima para ayudar al usuario; las reglas definitivas (p. ej. complejidad) las aplica el backend.
    const next: Record<string, string> = {};
    if (!editing && !EMAIL_RE.test(email.trim())) next.email = "Ingresa un correo válido";
    if (fullName.trim().length < 2) next.fullName = "Ingresa el nombre completo";
    if (!editing && password.length === 0) next.password = "Ingresa una contraseña";
    setErrors(next);
    if (Object.keys(next).length === 0) mutation.mutate();
  }

  const field = "w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-2";
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4 sm:items-center">
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby="user-form-title"
        onSubmit={onSubmit}
        noValidate
        className="w-full max-w-md space-y-4 rounded-lg bg-white dark:bg-slate-900 p-6 shadow-lg"
      >
        <h3 id="user-form-title" className="text-lg font-semibold">{editing ? "Editar usuario" : "Nuevo usuario"}</h3>

        {mutation.error && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{mutation.error.message}</p>}

        <div>
          <label htmlFor="u-email" className="mb-1 block text-sm font-medium">Correo</label>
          <input id="u-email" type="email" value={email} disabled={editing} onChange={(e) => setEmail(e.target.value)} className={`${field} disabled:bg-slate-100 dark:disabled:bg-slate-800`} />
          {errors.email && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.email}</p>}
        </div>
        <div>
          <label htmlFor="u-name" className="mb-1 block text-sm font-medium">Nombre completo</label>
          <input id="u-name" value={fullName} onChange={(e) => setFullName(e.target.value)} className={field} />
          {errors.fullName && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.fullName}</p>}
        </div>
        <div>
          <label htmlFor="u-role" className="mb-1 block text-sm font-medium">Rol</label>
          <select id="u-role" value={role} disabled={isSelf} onChange={(e) => setRole(e.target.value as Role)} className={`${field} disabled:bg-slate-100 dark:disabled:bg-slate-800`}>
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
          </select>
          {isSelf && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">No puedes cambiar tu propio rol.</p>}
        </div>
        {isSelf ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">Tu propia contraseña se cambia en «Mi perfil».</p>
        ) : (
          <div>
            <label htmlFor="u-pass" className="mb-1 block text-sm font-medium">{editing ? "Nueva contraseña (opcional)" : "Contraseña"}</label>
            <input id="u-pass" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} className={field} />
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Mínimo 10 caracteres, con mayúsculas, minúsculas y números.{editing && " Al cambiarla se cierran sus sesiones abiertas."}
            </p>
            {errors.password && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.password}</p>}
          </div>
        )}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm">Cancelar</button>
          <button type="submit" disabled={mutation.isPending} className="rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-1.5 text-sm text-white disabled:opacity-60">
            {mutation.isPending ? "Guardando…" : "Guardar"}
          </button>
        </div>
      </form>
    </div>
  );
}
