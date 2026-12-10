import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { useAuth } from "../auth/context";
import { ROLE_LABELS, changePassword, passwordProblem, updateProfile } from "../../services/auth";

const field = "w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-2";
const card = "rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm";
const primary = "rounded bg-slate-900 dark:bg-cobalt-500 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 dark:hover:bg-cobalt-400 disabled:opacity-50";

function ProfileForm() {
  const { user, updateUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const mutation = useMutation({
    mutationFn: () => updateProfile(fullName.trim()),
    onSuccess: (u) => {
      updateUser(u);
      setSaved(true);
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSaved(false);
    const problem = fullName.trim().length < 2 ? "Ingresa tu nombre completo (mínimo 2 caracteres)" : null;
    setError(problem);
    if (!problem) mutation.mutate();
  }

  if (!user) return null;
  return (
    <form onSubmit={onSubmit} noValidate className={card} aria-labelledby="profile-data-title">
      <h3 id="profile-data-title" className="mb-4 text-lg font-semibold">Mis datos</h3>
      <dl className="mb-4 grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-slate-500 dark:text-slate-400">Correo</dt>
          <dd className="break-all font-medium">{user.email}</dd>
        </div>
        <div>
          <dt className="text-slate-500 dark:text-slate-400">Rol</dt>
          <dd className="font-medium">{ROLE_LABELS[user.role]}</dd>
        </div>
      </dl>
      <label htmlFor="p-name" className="mb-1 block text-sm font-medium">Nombre completo</label>
      <input
        id="p-name"
        value={fullName}
        maxLength={150}
        autoComplete="name"
        onChange={(e) => {
          setFullName(e.target.value);
          setSaved(false);
        }}
        aria-invalid={!!error}
        className={field}
      />
      {error && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{error}</p>}
      <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">El correo, el rol y el estado de la cuenta los gestiona un administrador.</p>
      {mutation.isError && <p role="alert" className="mt-3 text-sm text-red-600 dark:text-red-400">{mutation.error.message}</p>}
      {saved && <p role="status" className="mt-3 text-sm text-emerald-700 dark:text-emerald-400">Datos guardados.</p>}
      <div className="mt-4 flex justify-end">
        <button type="submit" disabled={mutation.isPending} className={primary}>
          {mutation.isPending ? "Guardando…" : "Guardar datos"}
        </button>
      </div>
    </form>
  );
}

function PasswordForm() {
  const { setSession } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<{ current?: string; next?: string; confirm?: string }>({});
  const [done, setDone] = useState(false);

  const mutation = useMutation({
    mutationFn: () => changePassword(current, next),
    onSuccess: (data) => {
      setSession(data.access_token, data.user); // las demás sesiones (incluido el token anterior) quedan cerradas
      setCurrent("");
      setNext("");
      setConfirm("");
      setDone(true);
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setDone(false);
    const found: typeof errors = {};
    if (!current) found.current = "Ingresa tu contraseña actual";
    const problem = passwordProblem(next);
    if (problem) found.next = problem;
    else if (next === current) found.next = "Debe ser distinta de la actual";
    if (confirm !== next) found.confirm = "Las contraseñas no coinciden";
    setErrors(found);
    if (Object.keys(found).length === 0) mutation.mutate();
  }

  return (
    <form onSubmit={onSubmit} noValidate className={card} aria-labelledby="profile-pass-title">
      <h3 id="profile-pass-title" className="mb-1 text-lg font-semibold">Cambiar contraseña</h3>
      <p className="mb-4 text-sm text-slate-500 dark:text-slate-400">
        Al cambiarla se cierran todas tus sesiones en otros navegadores o dispositivos. Esta sesión sigue abierta.
      </p>
      <div className="space-y-4">
        <div>
          <label htmlFor="p-current" className="mb-1 block text-sm font-medium">Contraseña actual</label>
          <input id="p-current" type="password" autoComplete="current-password" value={current} maxLength={128}
            onChange={(e) => setCurrent(e.target.value)} aria-invalid={!!errors.current} className={field} />
          {errors.current && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.current}</p>}
        </div>
        <div>
          <label htmlFor="p-new" className="mb-1 block text-sm font-medium">Nueva contraseña</label>
          <input id="p-new" type="password" autoComplete="new-password" value={next} maxLength={128}
            onChange={(e) => setNext(e.target.value)} aria-invalid={!!errors.next} className={field} />
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Mínimo 10 caracteres, con mayúsculas, minúsculas y números.</p>
          {errors.next && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.next}</p>}
        </div>
        <div>
          <label htmlFor="p-confirm" className="mb-1 block text-sm font-medium">Repite la nueva contraseña</label>
          <input id="p-confirm" type="password" autoComplete="new-password" value={confirm} maxLength={128}
            onChange={(e) => setConfirm(e.target.value)} aria-invalid={!!errors.confirm} className={field} />
          {errors.confirm && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.confirm}</p>}
        </div>
      </div>
      {mutation.isError && <p role="alert" className="mt-3 text-sm text-red-600 dark:text-red-400">{mutation.error.message}</p>}
      {done && (
        <p role="status" className="mt-3 text-sm text-emerald-700 dark:text-emerald-400">
          Contraseña actualizada. Se cerraron tus otras sesiones.
        </p>
      )}
      <div className="mt-4 flex justify-end">
        <button type="submit" disabled={mutation.isPending} className={primary}>
          {mutation.isPending ? "Cambiando…" : "Cambiar contraseña"}
        </button>
      </div>
    </form>
  );
}

export default function ProfilePage() {
  return (
    <section>
      <h2 className="mb-6 text-2xl font-semibold">Mi perfil</h2>
      <div className="grid max-w-5xl grid-cols-1 gap-6 lg:grid-cols-2">
        <ProfileForm />
        <PasswordForm />
      </div>
    </section>
  );
}
