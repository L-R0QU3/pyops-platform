import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import ConfirmDialog from "../../components/ConfirmDialog";
import EmptyState from "../../components/EmptyState";
import StatusBadge from "../../components/StatusBadge";
import { useDebouncedValue } from "../../hooks/useDebouncedValue";
import { CHECK_TYPE_LABELS, listMonitors, type CheckType, type Monitor, type MonitorStatus } from "../../services/monitors";
import { formatDateTime, formatInterval } from "../../utils/format";
import { canWrite } from "../../utils/permissions";
import { useAuth } from "../auth/context";
import MonitorFormDialog from "./MonitorFormDialog";
import { useMonitorActions } from "./useMonitorActions";

const PAGE_SIZE = 20;
const STATUSES: MonitorStatus[] = ["ONLINE", "OFFLINE", "WARNING", "UNKNOWN"];

export default function MonitorsPage() {
  const { user } = useAuth();
  const writer = canWrite(user);
  const [search, setSearch] = useState("");
  const q = useDebouncedValue(search.trim(), 300);
  const [checkType, setCheckType] = useState<CheckType | "">("");
  const [status, setStatus] = useState<MonitorStatus | "">("");
  const [enabled, setEnabled] = useState<"" | "true" | "false">("");
  const [archived, setArchived] = useState(false);
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<{ monitor: Monitor | null } | null>(null);
  const [toArchive, setToArchive] = useState<Monitor | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const params = { q, check_type: checkType, status, enabled, archived, page, page_size: PAGE_SIZE };
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["monitors", params],
    queryFn: () => listMonitors(params),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });
  const actions = useMonitorActions(() => setToArchive(null));

  const filtersActive = q !== "" || checkType !== "" || status !== "" || enabled !== "";
  const resetPage = () => setPage(1);
  const clearFilters = () => { setSearch(""); setCheckType(""); setStatus(""); setEnabled(""); resetPage(); };
  const first = data && data.total > 0 ? (data.page - 1) * data.page_size + 1 : 0;
  const last = data ? Math.min(data.page * data.page_size, data.total) : 0;
  const field = "rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm";

  function runCheck(m: Monitor) {
    setNotice(null);
    actions.check.mutate(m.id, {
      onSuccess: (r) => setNotice(`${m.name}: ${r.result.status}${r.result.response_time_ms !== null ? ` (${Math.round(r.result.response_time_ms)} ms)` : ""}${r.result.error_message ? ` — ${r.result.error_message}` : ""}`),
    });
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-semibold">Monitoreo</h2>
        {writer && (
          <button type="button" onClick={() => setForm({ monitor: null })} className="flex items-center gap-1 rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-2 text-sm text-white">
            <Plus size={16} /> Nuevo monitor
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
        <div className="min-w-56 flex-1">
          <label htmlFor="f-search" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Buscar</label>
          <input id="f-search" type="search" placeholder="Nombre o destino…" value={search}
            onChange={(e) => { setSearch(e.target.value); resetPage(); }} className={`${field} w-full`} />
        </div>
        <div>
          <label htmlFor="f-type" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Tipo</label>
          <select id="f-type" value={checkType} onChange={(e) => { setCheckType(e.target.value as CheckType | ""); resetPage(); }} className={field}>
            <option value="">Todos</option>
            {(Object.keys(CHECK_TYPE_LABELS) as CheckType[]).map((t) => <option key={t} value={t}>{CHECK_TYPE_LABELS[t]}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-status" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Estado</label>
          <select id="f-status" value={status} onChange={(e) => { setStatus(e.target.value as MonitorStatus | ""); resetPage(); }} className={field}>
            <option value="">Todos</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-enabled" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Ejecución</label>
          <select id="f-enabled" value={enabled} onChange={(e) => { setEnabled(e.target.value as "" | "true" | "false"); resetPage(); }} className={field}>
            <option value="">Todos</option>
            <option value="true">Activos</option>
            <option value="false">Pausados</option>
          </select>
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={archived} onChange={(e) => { setArchived(e.target.checked); resetPage(); }} /> Ver archivados
        </label>
        {filtersActive && <button type="button" onClick={clearFilters} className="pb-2 text-sm underline">Limpiar filtros</button>}
      </div>

      {notice && <p role="status" className="rounded bg-blue-50 dark:bg-blue-950/40 p-3 text-sm text-blue-800 dark:text-blue-300">{notice}</p>}
      {actions.error && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{actions.error.message}</p>}
      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando monitores…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudieron cargar los monitores: {error.message}
          <button type="button" onClick={() => refetch()} disabled={isFetching} className="ml-3 underline">Reintentar</button>
        </div>
      )}

      {data && data.total === 0 && (
        filtersActive ? (
          <EmptyState title="Sin resultados para los filtros aplicados" hint="Prueba con otra búsqueda o limpia los filtros." />
        ) : archived ? (
          <EmptyState title="No hay monitores archivados" />
        ) : (
          <EmptyState title="Aún no hay monitores registrados" hint={writer ? "Crea el primero con «Nuevo monitor»." : "Un técnico o administrador puede registrarlos."} />
        )
      )}

      {data && data.total > 0 && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400">
                <tr><th className="p-3">Nombre</th><th>Tipo</th><th>Destino</th><th>Estado</th><th>Última comprobación</th><th>Cada</th><th>Activo</th><th className="pr-3 text-right">Acciones</th></tr>
              </thead>
              <tbody className="divide-y">
                {data.items.map((m) => (
                  <tr key={m.id}>
                    <td className="p-3">
                      <Link to={`/monitors/${m.id}`} className="font-medium text-blue-700 dark:text-blue-400 hover:underline">{m.name}</Link>
                      {!m.is_enabled && !m.is_archived && <span className="ml-2 rounded bg-slate-200 dark:bg-slate-700 px-1.5 py-0.5 text-xs text-slate-700 dark:text-slate-300">Pausado</span>}
                    </td>
                    <td>{CHECK_TYPE_LABELS[m.check_type]}</td>
                    <td className="max-w-56 truncate" title={m.target}>{m.target}{m.port ? `:${m.port}` : ""}</td>
                    <td><StatusBadge status={m.current_status} /></td>
                    <td>{formatDateTime(m.last_checked_at)}</td>
                    <td>{formatInterval(m.interval_seconds)}</td>
                    <td>{m.asset_name ?? "—"}</td>
                    <td className="space-x-2 whitespace-nowrap pr-3 text-right">
                      {writer && !m.is_archived && (
                        <button type="button" aria-label={`Comprobar ahora ${m.name}`} disabled={actions.check.isPending && actions.check.variables === m.id} onClick={() => runCheck(m)} className="underline disabled:opacity-50">
                          {actions.check.isPending && actions.check.variables === m.id ? "Comprobando…" : "Comprobar"}
                        </button>
                      )}
                      {writer && !m.is_archived && (
                        <button type="button" aria-label={`${m.is_enabled ? "Pausar" : "Reanudar"} ${m.name}`} onClick={() => actions.toggle.mutate(m)} className="underline">
                          {m.is_enabled ? "Pausar" : "Reanudar"}
                        </button>
                      )}
                      {writer && !m.is_archived && <button type="button" aria-label={`Editar ${m.name}`} onClick={() => setForm({ monitor: m })} className="underline">Editar</button>}
                      {writer && !m.is_archived && <button type="button" aria-label={`Archivar ${m.name}`} onClick={() => setToArchive(m)} className="text-red-600 dark:text-red-400 underline">Archivar</button>}
                      {writer && m.is_archived && <button type="button" aria-label={`Restaurar ${m.name}`} onClick={() => actions.restore.mutate(m.id)} className="underline">Restaurar</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between text-sm text-slate-600 dark:text-slate-400">
            <span>Mostrando {first}–{last} de {data.total}</span>
            <div className="flex items-center gap-2">
              <button type="button" onClick={() => setPage(page - 1)} disabled={page <= 1} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 disabled:opacity-40">Anterior</button>
              <span>Página {data.page} de {data.pages}</span>
              <button type="button" onClick={() => setPage(page + 1)} disabled={page >= data.pages} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 disabled:opacity-40">Siguiente</button>
            </div>
          </div>
        </>
      )}

      {form && <MonitorFormDialog monitor={form.monitor} onClose={() => setForm(null)} />}
      {toArchive && (
        <ConfirmDialog title="Archivar monitor" confirmLabel="Archivar" busy={actions.archive.isPending} onCancel={() => setToArchive(null)} onConfirm={() => actions.archive.mutate(toArchive.id)}>
          «{toArchive.name}» dejará de comprobarse y de aparecer en el listado principal. Su historial se conserva y podrás restaurarlo (quedará pausado hasta que lo reanudes).
        </ConfirmDialog>
      )}
    </section>
  );
}
