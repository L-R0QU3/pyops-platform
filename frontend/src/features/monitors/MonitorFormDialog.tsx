import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listAssets } from "../../services/assets";
import { CHECK_TYPE_LABELS, createMonitor, updateMonitor, type CheckType, type Monitor, type MonitorInput } from "../../services/monitors";

interface Props {
  monitor: Monitor | null; // null = crear
  onClose: () => void;
}

function FieldError({ message }: { message?: string }) {
  return message ? <p className="mt-1 text-sm text-red-600 dark:text-red-400">{message}</p> : null;
}

const toInt = (v: string): number | null => (v.trim() === "" || Number.isNaN(Number(v)) ? null : Math.trunc(Number(v)));

export default function MonitorFormDialog({ monitor, onClose }: Props) {
  const qc = useQueryClient();
  const editing = monitor !== null;
  const { data: assets } = useQuery({ queryKey: ["assets-for-monitors"], queryFn: () => listAssets({ page: 1, page_size: 100, sort: "name", order: "asc" }) });

  const [f, setF] = useState({
    name: monitor?.name ?? "",
    check_type: (monitor?.check_type ?? "https") as CheckType,
    target: monitor?.target ?? "",
    port: monitor?.port?.toString() ?? "",
    interval_seconds: String(monitor?.interval_seconds ?? 60),
    timeout_seconds: String(monitor?.timeout_seconds ?? 10),
    warning_threshold_ms: monitor?.warning_threshold_ms?.toString() ?? "",
    asset_id: monitor?.asset_id?.toString() ?? "",
    is_enabled: monitor?.is_enabled ?? true,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));
  const isTcp = f.check_type === "tcp";

  const mutation = useMutation({
    mutationFn: (payload: MonitorInput) => (editing ? updateMonitor(monitor.id, payload) : createMonitor(payload)),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["monitors"] }),
        qc.invalidateQueries({ queryKey: ["dashboard-summary"] }),
        ...(editing ? [qc.invalidateQueries({ queryKey: ["monitor", monitor.id] }), qc.invalidateQueries({ queryKey: ["monitor-stats", monitor.id] })] : []),
      ]);
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    // Ayuda al usuario; las reglas de seguridad del destino (SSRF) las aplica SIEMPRE el backend.
    const interval = toInt(f.interval_seconds);
    const timeout = toInt(f.timeout_seconds);
    const warn = toInt(f.warning_threshold_ms);
    const port = toInt(f.port);
    const next: Record<string, string> = {};
    if (f.name.trim().length < 2) next.name = "Ingresa un nombre";
    if (f.target.trim() === "") next.target = isTcp ? "Ingresa el host o la IP" : "Ingresa la URL";
    if (isTcp && (port === null || port < 1 || port > 65535)) next.port = "Indica un puerto entre 1 y 65535";
    if (interval === null || interval < 30 || interval > 86400) next.interval = "El intervalo debe estar entre 30 y 86400 segundos";
    if (timeout === null || timeout < 1 || timeout > 60) next.timeout = "El tiempo de espera debe estar entre 1 y 60 segundos";
    else if (interval !== null && timeout > interval) next.timeout = "El tiempo de espera no puede ser mayor que el intervalo";
    if (f.warning_threshold_ms.trim() !== "" && (warn === null || warn <= 0 || (timeout !== null && warn >= timeout * 1000))) {
      next.warn = "Debe ser mayor que 0 y menor que el tiempo de espera";
    }
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    mutation.mutate({
      name: f.name.trim(),
      check_type: f.check_type,
      target: f.target.trim(),
      port: isTcp ? port : null,
      interval_seconds: interval!,
      timeout_seconds: timeout!,
      warning_threshold_ms: f.warning_threshold_ms.trim() === "" ? null : warn,
      is_enabled: f.is_enabled,
      asset_id: f.asset_id === "" ? null : Number(f.asset_id),
    });
  }

  const input = "w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-2";
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4 sm:items-center">
      <form role="dialog" aria-modal="true" aria-labelledby="monitor-form-title" onSubmit={onSubmit} noValidate
        className="my-8 w-full max-w-xl space-y-4 rounded-lg bg-white dark:bg-slate-900 p-6 shadow-lg">
        <h3 id="monitor-form-title" className="text-lg font-semibold">{editing ? "Editar monitor" : "Nuevo monitor"}</h3>
        {mutation.error && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{mutation.error.message}</p>}

        <div>
          <label htmlFor="m-name" className="mb-1 block text-sm font-medium">Nombre</label>
          <input id="m-name" maxLength={150} value={f.name} onChange={set("name")} className={input} />
          <FieldError message={errors.name} />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="m-type" className="mb-1 block text-sm font-medium">Tipo de comprobación</label>
            <select id="m-type" value={f.check_type} onChange={set("check_type")} className={input}>
              {(Object.keys(CHECK_TYPE_LABELS) as CheckType[]).map((t) => <option key={t} value={t}>{CHECK_TYPE_LABELS[t]}</option>)}
            </select>
          </div>
          {isTcp && (
            <div>
              <label htmlFor="m-port" className="mb-1 block text-sm font-medium">Puerto</label>
              <input id="m-port" inputMode="numeric" value={f.port} onChange={set("port")} className={input} />
              <FieldError message={errors.port} />
            </div>
          )}
        </div>
        <div>
          <label htmlFor="m-target" className="mb-1 block text-sm font-medium">{isTcp ? "Host o IP" : "URL"}</label>
          <input id="m-target" maxLength={500} placeholder={isTcp ? "ejemplo.com" : `${f.check_type}://ejemplo.com/salud`} value={f.target} onChange={set("target")} className={input} />
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Solo se permiten destinos públicos. Direcciones privadas, loopback, link-local y de metadatos cloud están bloqueadas por seguridad.
          </p>
          <FieldError message={errors.target} />
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="m-interval" className="mb-1 block text-sm font-medium">Intervalo (s)</label>
            <input id="m-interval" inputMode="numeric" value={f.interval_seconds} onChange={set("interval_seconds")} className={input} />
            <FieldError message={errors.interval} />
          </div>
          <div>
            <label htmlFor="m-timeout" className="mb-1 block text-sm font-medium">Tiempo de espera (s)</label>
            <input id="m-timeout" inputMode="numeric" value={f.timeout_seconds} onChange={set("timeout_seconds")} className={input} />
            <FieldError message={errors.timeout} />
          </div>
          <div>
            <label htmlFor="m-warn" className="mb-1 block text-sm font-medium">Advertir si tarda más de (ms)</label>
            <input id="m-warn" inputMode="numeric" placeholder="Opcional" value={f.warning_threshold_ms} onChange={set("warning_threshold_ms")} className={input} />
            <FieldError message={errors.warn} />
          </div>
        </div>
        <div>
          <label htmlFor="m-asset" className="mb-1 block text-sm font-medium">Activo asociado</label>
          <select id="m-asset" value={f.asset_id} onChange={set("asset_id")} className={input}>
            <option value="">Sin activo asociado</option>
            {assets?.items.map((a) => <option key={a.id} value={a.id}>{a.name} ({a.inventory_code})</option>)}
          </select>
        </div>
        {!editing && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={f.is_enabled} onChange={(e) => setF((p) => ({ ...p, is_enabled: e.target.checked }))} /> Empezar a comprobar de inmediato
          </label>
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
