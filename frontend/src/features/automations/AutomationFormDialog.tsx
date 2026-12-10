import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createTask, listTaskTypes, updateTask, type AutomationTask, type ConfigValue, type TaskField } from "../../services/automations";
import { formatFrequency } from "../../utils/format";

const UNITS = [
  { key: "s", label: "segundos", mult: 1 },
  { key: "min", label: "minutos", mult: 60 },
  { key: "h", label: "horas", mult: 3600 },
  { key: "d", label: "días", mult: 86400 },
] as const;
type Unit = (typeof UNITS)[number]["key"];

function splitFrequency(seconds: number): { value: string; unit: Unit } {
  for (const u of [...UNITS].reverse()) if (seconds % u.mult === 0) return { value: String(seconds / u.mult), unit: u.key };
  return { value: String(seconds), unit: "s" };
}

function FieldError({ message }: { message?: string }) {
  return message ? <p className="mt-1 text-sm text-red-600 dark:text-red-400">{message}</p> : null;
}

function initialConfig(fields: TaskField[], source: Record<string, ConfigValue>): Record<string, string | boolean> {
  const out: Record<string, string | boolean> = {};
  for (const f of fields) {
    const v = source[f.key] ?? f.default;
    out[f.key] = f.kind === "bool" ? Boolean(v) : String(v);
  }
  return out;
}

interface Props {
  task: AutomationTask | null; // null = crear
  onClose: () => void;
}

export default function AutomationFormDialog({ task, onClose }: Props) {
  const qc = useQueryClient();
  const editing = task !== null;
  const { data: types, isPending, error: typesError } = useQuery({ queryKey: ["automation-types"], queryFn: listTaskTypes, staleTime: 300_000 });
  const creatable = (types ?? []).filter((t) => !t.singleton);

  const [typeKey, setTypeKey] = useState(task?.task_type ?? "");
  const type = (types ?? []).find((t) => t.task_type === (editing ? task.task_type : typeKey)) ?? null;
  const [name, setName] = useState(task?.name ?? "");
  const [description, setDescription] = useState(task?.description ?? "");
  const initialFreq = splitFrequency(task?.frequency_seconds ?? 0);
  const [freqValue, setFreqValue] = useState(editing ? initialFreq.value : "");
  const [freqUnit, setFreqUnit] = useState<Unit>(editing ? initialFreq.unit : "h");
  const [enabled, setEnabled] = useState(task?.is_enabled ?? true);
  const [config, setConfig] = useState<Record<string, string | boolean>>(editing && type ? initialConfig(type.fields, task.config) : {});
  const [errors, setErrors] = useState<Record<string, string>>({});

  function pickType(key: string) {
    setTypeKey(key);
    const t = (types ?? []).find((x) => x.task_type === key);
    if (t) {
      const f = splitFrequency(t.default_frequency);
      setFreqValue(f.value);
      setFreqUnit(f.unit);
      setConfig(initialConfig(t.fields, t.default_config));
    }
  }

  const mutation = useMutation({
    mutationFn: (payload: { frequency_seconds: number; config: Record<string, ConfigValue> }) =>
      editing
        ? updateTask(task.id, { name: name.trim(), description: description.trim() || null, ...payload })
        : createTask({ name: name.trim(), description: description.trim() || null, task_type: typeKey, is_enabled: enabled, ...payload }),
    onSuccess: async () => {
      await Promise.all([qc.invalidateQueries({ queryKey: ["automations"] }), qc.invalidateQueries({ queryKey: ["audit"] })]);
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    // Ayuda al usuario; el catálogo y los rangos los valida SIEMPRE el backend.
    const next: Record<string, string> = {};
    if (!type) next.type = "Elige el tipo de tarea";
    if (name.trim().length < 2) next.name = "Ingresa un nombre";
    const mult = UNITS.find((u) => u.key === freqUnit)!.mult;
    const seconds = Number(freqValue) * mult;
    if (freqValue.trim() === "" || !Number.isInteger(seconds) || seconds <= 0) next.frequency = "Ingresa una frecuencia válida";
    else if (type && (seconds < type.min_frequency || seconds > type.max_frequency)) {
      next.frequency = `Debe estar entre ${formatFrequency(type.min_frequency).replace("cada ", "")} y ${formatFrequency(type.max_frequency).replace("cada ", "")}`;
    }
    const cfg: Record<string, ConfigValue> = {};
    for (const f of type?.fields ?? []) {
      const raw = config[f.key];
      if (f.kind === "bool") cfg[f.key] = Boolean(raw);
      else {
        const n = Number(raw);
        if (String(raw).trim() === "" || !Number.isInteger(n) || (f.min !== null && n < f.min) || (f.max !== null && n > f.max)) {
          next[`cfg_${f.key}`] = `Debe ser un entero entre ${f.min} y ${f.max}`;
        } else cfg[f.key] = n;
      }
    }
    setErrors(next);
    if (Object.keys(next).length === 0) mutation.mutate({ frequency_seconds: seconds, config: cfg });
  }

  const input = "w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-2";
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4 sm:items-center">
      <form role="dialog" aria-modal="true" aria-labelledby="auto-form-title" onSubmit={onSubmit} noValidate className="my-8 w-full max-w-xl space-y-4 rounded-lg bg-white dark:bg-slate-900 p-6 shadow-lg">
        <h3 id="auto-form-title" className="text-lg font-semibold">{editing ? "Editar tarea" : "Nueva tarea"}</h3>
        <p className="rounded bg-slate-50 dark:bg-slate-800/50 p-2 text-xs text-slate-600 dark:text-slate-400">Solo se pueden usar operaciones predefinidas y seguras. No es posible ejecutar comandos ni código propio.</p>
        {typesError && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">No se pudo cargar el catálogo de tareas: {typesError.message}</p>}
        {mutation.error && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{mutation.error.message}</p>}
        {isPending && <p role="status" className="text-sm text-slate-500 dark:text-slate-400">Cargando catálogo…</p>}

        {!editing && types && (
          <div>
            <label htmlFor="t-type" className="mb-1 block text-sm font-medium">Tipo de tarea</label>
            <select id="t-type" value={typeKey} onChange={(e) => pickType(e.target.value)} className={input}>
              <option value="">Selecciona…</option>
              {creatable.map((t) => <option key={t.task_type} value={t.task_type}>{t.label}</option>)}
            </select>
            {type && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{type.description}</p>}
            <FieldError message={errors.type} />
          </div>
        )}
        {editing && type && <p className="text-sm text-slate-600 dark:text-slate-400"><span className="font-medium">Tipo:</span> {type.label}</p>}

        <div>
          <label htmlFor="t-name" className="mb-1 block text-sm font-medium">Nombre</label>
          <input id="t-name" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} className={input} />
          <FieldError message={errors.name} />
        </div>
        <div>
          <label htmlFor="t-desc" className="mb-1 block text-sm font-medium">Descripción</label>
          <textarea id="t-desc" rows={2} maxLength={1000} value={description} onChange={(e) => setDescription(e.target.value)} className={input} />
        </div>

        {type && (
          <>
            <div>
              <span className="mb-1 block text-sm font-medium">Frecuencia</span>
              <div className="flex gap-2">
                <input aria-label="Cada" inputMode="numeric" value={freqValue} onChange={(e) => setFreqValue(e.target.value)} className={`${input} w-28`} />
                <select aria-label="Unidad" value={freqUnit} onChange={(e) => setFreqUnit(e.target.value as Unit)} className={`${input} w-36`}>
                  {UNITS.map((u) => <option key={u.key} value={u.key}>{u.label}</option>)}
                </select>
              </div>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Permitido: de {formatFrequency(type.min_frequency).replace("cada ", "")} a {formatFrequency(type.max_frequency).replace("cada ", "")}.</p>
              <FieldError message={errors.frequency} />
            </div>
            {type.fields.map((f) => (
              <div key={f.key}>
                {f.kind === "bool" ? (
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={Boolean(config[f.key])} onChange={(e) => setConfig((c) => ({ ...c, [f.key]: e.target.checked }))} /> {f.label}
                  </label>
                ) : (
                  <>
                    <label htmlFor={`cfg-${f.key}`} className="mb-1 block text-sm font-medium">{f.label}</label>
                    <input id={`cfg-${f.key}`} inputMode="numeric" value={String(config[f.key] ?? "")} onChange={(e) => setConfig((c) => ({ ...c, [f.key]: e.target.value }))} className={input} />
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Entre {f.min} y {f.max}.</p>
                  </>
                )}
                <FieldError message={errors[`cfg_${f.key}`]} />
              </div>
            ))}
            {!editing && (
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} /> Habilitar al crear
              </label>
            )}
          </>
        )}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm">Cancelar</button>
          <button type="submit" disabled={mutation.isPending || isPending} className="rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-1.5 text-sm text-white disabled:opacity-60">{mutation.isPending ? "Guardando…" : "Guardar"}</button>
        </div>
      </form>
    </div>
  );
}
