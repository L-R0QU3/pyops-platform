import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import ConfirmDialog from "../../components/ConfirmDialog";
import EmptyState from "../../components/EmptyState";
import Pagination from "../../components/Pagination";
import ResultBadge from "../../components/ResultBadge";
import { deleteTask, listRuns, listTasks, listTaskTypes, runTask, updateTask, type AutomationTask, type RunStatus } from "../../services/automations";
import { formatDateTime, formatFrequency, formatMs } from "../../utils/format";
import { canWrite } from "../../utils/permissions";
import { useAuth } from "../auth/context";
import AutomationFormDialog from "./AutomationFormDialog";

const PAGE_SIZE = 10;

function StateBadge({ task }: { task: AutomationTask }) {
  if (task.is_running) return <span className="rounded bg-blue-100 dark:bg-blue-900/50 px-2 py-0.5 text-xs font-medium text-blue-800 dark:text-blue-300">En ejecución</span>;
  return task.is_enabled
    ? <span className="rounded bg-green-100 dark:bg-green-900/40 px-2 py-0.5 text-xs font-medium text-green-800 dark:text-green-300">Habilitada</span>
    : <span className="rounded bg-slate-200 dark:bg-slate-700 px-2 py-0.5 text-xs font-medium text-slate-700 dark:text-slate-300">Deshabilitada</span>;
}

/** Acciones que merecen confirmación: apagar el monitoreo y encender un borrado automático de datos. */
function confirmMessage(task: AutomationTask, enabling: boolean): string | null {
  if (!enabling && task.task_type === "run_due_checks") return "Al deshabilitar esta tarea se detiene TODO el monitoreo automático: los monitores dejarán de comprobarse hasta que la vuelvas a habilitar.";
  if (enabling && task.task_type === "cleanup_old_results") return "Al habilitar esta tarea se eliminarán automáticamente los registros anteriores a la retención configurada. Las alertas sin leer y la auditoría nunca se borran.";
  return null;
}

export default function AutomationsPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const operator = canWrite(user);
  const qc = useQueryClient();
  const tasks = useQuery({ queryKey: ["automations"], queryFn: listTasks, refetchInterval: 10_000 });
  const { data: types } = useQuery({ queryKey: ["automation-types"], queryFn: listTaskTypes, staleTime: 300_000 });

  const [runTaskId, setRunTaskId] = useState("");
  const [runStatus, setRunStatus] = useState<RunStatus | "">("");
  const [runTrigger, setRunTrigger] = useState<"" | "schedule" | "manual">("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<{ task: AutomationTask | null } | null>(null);
  const [toDelete, setToDelete] = useState<AutomationTask | null>(null);
  const [toToggle, setToToggle] = useState<AutomationTask | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const runParams = { task_id: runTaskId, status: runStatus, trigger: runTrigger, page, page_size: PAGE_SIZE };
  const runs = useQuery({ queryKey: ["automation-runs", runParams], queryFn: () => listRuns(runParams), placeholderData: keepPreviousData, refetchInterval: 15_000 });

  const refresh = () => Promise.all(["automations", "automation-runs", "audit", "alerts", "alerts-unread", "dashboard-summary"].map((k) => qc.invalidateQueries({ queryKey: [k] })));
  const run = useMutation({ mutationFn: (t: AutomationTask) => runTask(t.id), onSuccess: refresh });
  const toggle = useMutation({ mutationFn: (t: AutomationTask) => updateTask(t.id, { is_enabled: !t.is_enabled }), onSuccess: refresh, onSettled: () => setToToggle(null) });
  const remove = useMutation({ mutationFn: (t: AutomationTask) => deleteTask(t.id), onSuccess: refresh, onSettled: () => setToDelete(null) });
  const actionError = run.error ?? toggle.error ?? remove.error;
  const field = "rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm";

  function requestToggle(t: AutomationTask) {
    if (confirmMessage(t, !t.is_enabled)) setToToggle(t);
    else toggle.mutate(t);
  }
  function runNow(t: AutomationTask) {
    setNotice(null);
    run.mutate(t, { onSuccess: (r) => setNotice(`${t.name}: ${r.run.status} — ${r.run.message ?? "sin mensaje"}`) });
  }
  const configSummary = (t: AutomationTask) =>
    (types?.find((x) => x.task_type === t.task_type)?.fields ?? []).map((f) => `${f.label}: ${typeof t.config[f.key] === "boolean" ? (t.config[f.key] ? "sí" : "no") : t.config[f.key]}`);

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Automatizaciones</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">Solo operaciones predefinidas y seguras: no es posible ejecutar comandos ni código propio.</p>
        </div>
        {isAdmin && (
          <button type="button" onClick={() => setForm({ task: null })} className="flex items-center gap-1 rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-2 text-sm text-white"><Plus size={16} /> Nueva tarea</button>
        )}
      </div>

      {notice && <p role="status" className="rounded bg-blue-50 dark:bg-blue-950/40 p-3 text-sm text-blue-800 dark:text-blue-300">{notice}</p>}
      {actionError && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{actionError.message}</p>}
      {tasks.isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando tareas…</p>}
      {tasks.error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudieron cargar las tareas: {tasks.error.message}
          <button type="button" onClick={() => tasks.refetch()} className="ml-3 underline">Reintentar</button>
        </div>
      )}
      {tasks.data && tasks.data.length === 0 && <EmptyState title="No hay tareas" hint="Las tareas predefinidas se crean al iniciar el sistema." />}

      <div className="space-y-3">
        {tasks.data?.map((t) => (
          <article key={t.id} className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <h3 className="flex flex-wrap items-center gap-2 font-semibold">{t.name} <StateBadge task={t} /></h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">{t.task_type_label}</p>
                {t.description && <p className="text-sm text-slate-700 dark:text-slate-300">{t.description}</p>}
                {configSummary(t).length > 0 && <p className="text-xs text-slate-500 dark:text-slate-400">{configSummary(t).join(" · ")}</p>}
              </div>
              <div className="flex flex-wrap gap-2 text-sm">
                {operator && <button type="button" aria-label={`Ejecutar ahora ${t.name}`} disabled={run.isPending && run.variables?.id === t.id} onClick={() => runNow(t)} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-60">{run.isPending && run.variables?.id === t.id ? "Ejecutando…" : "Ejecutar ahora"}</button>}
                {operator && <button type="button" aria-label={`${t.is_enabled ? "Deshabilitar" : "Habilitar"} ${t.name}`} onClick={() => requestToggle(t)} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 hover:bg-slate-50 dark:hover:bg-slate-800">{t.is_enabled ? "Deshabilitar" : "Habilitar"}</button>}
                {isAdmin && <button type="button" aria-label={`Editar ${t.name}`} onClick={() => setForm({ task: t })} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 hover:bg-slate-50 dark:hover:bg-slate-800">Editar</button>}
                {isAdmin && t.can_delete && <button type="button" aria-label={`Eliminar ${t.name}`} onClick={() => setToDelete(t)} className="rounded border border-red-300 dark:border-red-800 px-3 py-1 text-red-700 dark:text-red-300 hover:bg-red-50 dark:hover:bg-red-950/40">Eliminar</button>}
              </div>
            </div>
            <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-4">
              <div><dt className="text-xs text-slate-500 dark:text-slate-400">Frecuencia</dt><dd>{formatFrequency(t.frequency_seconds)}</dd></div>
              <div><dt className="text-xs text-slate-500 dark:text-slate-400">Última ejecución</dt><dd>{formatDateTime(t.last_run_at)}</dd></div>
              <div><dt className="text-xs text-slate-500 dark:text-slate-400">Próxima ejecución</dt><dd>{t.is_enabled ? formatDateTime(t.next_run_at) : "—"}</dd></div>
              <div>
                <dt className="text-xs text-slate-500 dark:text-slate-400">Resultado de la última ejecución</dt>
                <dd>{t.last_result ? <span className="flex flex-wrap items-center gap-2"><ResultBadge status={t.last_result} /><span className="text-xs text-slate-600 dark:text-slate-400">{t.last_message}</span></span> : "Sin ejecuciones"}</dd>
              </div>
            </dl>
          </article>
        ))}
      </div>

      <section className="space-y-3">
        <h3 className="text-lg font-semibold">Historial de ejecuciones</h3>
        <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
          <div>
            <label htmlFor="r-task" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Tarea</label>
            <select id="r-task" value={runTaskId} onChange={(e) => { setRunTaskId(e.target.value); setPage(1); }} className={field}>
              <option value="">Todas</option>
              {tasks.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="r-status" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Resultado</label>
            <select id="r-status" value={runStatus} onChange={(e) => { setRunStatus(e.target.value as RunStatus | ""); setPage(1); }} className={field}>
              <option value="">Todos</option><option value="OK">OK</option><option value="WARNING">WARNING</option><option value="ERROR">ERROR</option>
            </select>
          </div>
          <div>
            <label htmlFor="r-trigger" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Origen</label>
            <select id="r-trigger" value={runTrigger} onChange={(e) => { setRunTrigger(e.target.value as "" | "schedule" | "manual"); setPage(1); }} className={field}>
              <option value="">Todos</option><option value="schedule">Programada</option><option value="manual">Manual</option>
            </select>
          </div>
        </div>

        {runs.isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando historial…</p>}
        {runs.error && (
          <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
            No se pudo cargar el historial de ejecuciones: {runs.error.message}
            <button type="button" onClick={() => runs.refetch()} className="ml-3 underline">Reintentar</button>
          </div>
        )}
        {runs.data && runs.data.total === 0 && <EmptyState title="Aún no hay ejecuciones registradas" hint="Aparecerán cuando una tarea se ejecute (programada o manualmente)." />}
        {runs.data && runs.data.total > 0 && (
          <>
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400"><tr><th className="p-3">Fecha</th><th>Tarea</th><th>Origen</th><th>Usuario</th><th>Resultado</th><th>Duración</th><th>Mensaje</th></tr></thead>
                <tbody className="divide-y">
                  {runs.data.items.map((r) => (
                    <tr key={r.id} className="align-top">
                      <td className="whitespace-nowrap p-3">{formatDateTime(r.started_at)}</td>
                      <td>{r.task_name}{r.task_id === null && <span className="ml-1 text-xs text-slate-400 dark:text-slate-500">(eliminada)</span>}</td>
                      <td>{r.trigger === "manual" ? "Manual" : "Programada"}</td>
                      <td>{r.triggered_by_name ?? "Sistema"}</td>
                      <td><ResultBadge status={r.status} /></td>
                      <td>{formatMs(r.duration_ms)}</td>
                      <td className="max-w-md">
                        {r.message ?? "—"}
                        {r.details && <details className="mt-1"><summary className="cursor-pointer text-xs text-blue-700 dark:text-blue-400">Ver detalle</summary><pre className="mt-1 max-h-48 overflow-auto rounded bg-slate-50 dark:bg-slate-800/50 p-2 text-xs">{JSON.stringify(r.details, null, 2)}</pre></details>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={runs.data.page} pages={runs.data.pages} total={runs.data.total} pageSize={runs.data.page_size} onPage={setPage} />
          </>
        )}
      </section>

      {form && <AutomationFormDialog task={form.task} onClose={() => setForm(null)} />}
      {toDelete && (
        <ConfirmDialog title="Eliminar tarea" confirmLabel="Eliminar" busy={remove.isPending} onCancel={() => setToDelete(null)} onConfirm={() => remove.mutate(toDelete)}>
          «{toDelete.name}» dejará de ejecutarse. Su historial de ejecuciones se conserva.
        </ConfirmDialog>
      )}
      {toToggle && (
        <ConfirmDialog title={toToggle.is_enabled ? "Deshabilitar tarea" : "Habilitar tarea"} confirmLabel={toToggle.is_enabled ? "Deshabilitar" : "Habilitar"} busy={toggle.isPending} onCancel={() => setToToggle(null)} onConfirm={() => toggle.mutate(toToggle)}>
          {confirmMessage(toToggle, !toToggle.is_enabled)}
        </ConfirmDialog>
      )}
    </section>
  );
}
