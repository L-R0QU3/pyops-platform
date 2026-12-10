import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import ConfirmDialog from "../../components/ConfirmDialog";
import EmptyState from "../../components/EmptyState";
import StatusBadge from "../../components/StatusBadge";
import { CHECK_TYPE_LABELS, getMonitor, getMonitorHistory, getMonitorStats, type MonitorStatus } from "../../services/monitors";
import { formatDateTime, formatInterval, formatMs, formatPercent } from "../../utils/format";
import { canWrite } from "../../utils/permissions";
import { useAuth } from "../auth/context";
import MonitorFormDialog from "./MonitorFormDialog";
import ResponseChart from "./ResponseChart";
import { useMonitorActions } from "./useMonitorActions";

const HISTORY_PAGE_SIZE = 20;
const STATUSES: MonitorStatus[] = ["ONLINE", "OFFLINE", "WARNING", "UNKNOWN"];

export default function MonitorDetailPage() {
  const id = Number(useParams().id);
  const valid = Number.isInteger(id) && id > 0;
  const { user } = useAuth();
  const writer = canWrite(user);
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [histPage, setHistPage] = useState(1);
  const [histStatus, setHistStatus] = useState<MonitorStatus | "">("");

  const monitor = useQuery({ queryKey: ["monitor", id], queryFn: () => getMonitor(id), enabled: valid, refetchInterval: 15_000 });
  const ready = valid && monitor.isSuccess;
  const stats = useQuery({ queryKey: ["monitor-stats", id], queryFn: () => getMonitorStats(id), enabled: ready, refetchInterval: 15_000 });
  const chart = useQuery({ queryKey: ["monitor-chart", id], queryFn: () => getMonitorHistory(id, { page: 1, page_size: 50 }), enabled: ready, refetchInterval: 15_000 });
  const history = useQuery({
    queryKey: ["monitor-history", id, histPage, histStatus],
    queryFn: () => getMonitorHistory(id, { page: histPage, page_size: HISTORY_PAGE_SIZE, status: histStatus }),
    enabled: ready,
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });
  const actions = useMonitorActions(() => setConfirming(false));

  if (!valid || monitor.error) {
    return (
      <section role="alert" className="space-y-2">
        <h2 className="text-2xl font-semibold">Monitor no disponible</h2>
        <p className="text-slate-500 dark:text-slate-400">{valid ? (monitor.error as Error).message : "Identificador de monitor inválido"}</p>
        <Link to="/monitors" className="underline">Volver a Monitoreo</Link>
      </section>
    );
  }
  if (monitor.isPending) return <p role="status" className="text-slate-500 dark:text-slate-400">Cargando monitor…</p>;

  const m = monitor.data;
  const rows: [string, string][] = [
    ["Tipo", CHECK_TYPE_LABELS[m.check_type]],
    ["Destino", m.port ? `${m.target}:${m.port}` : m.target],
    ["Intervalo", formatInterval(m.interval_seconds)],
    ["Tiempo de espera", `${m.timeout_seconds} s`],
    ["Advertir si tarda más de", m.warning_threshold_ms ? `${m.warning_threshold_ms} ms` : "—"],
    ["Última comprobación", formatDateTime(m.last_checked_at)],
    ["Próxima comprobación", m.is_enabled ? formatDateTime(m.next_check_at) : "—"],
    ["Creado", formatDateTime(m.created_at)],
  ];

  function runCheck() {
    setNotice(null);
    actions.check.mutate(m.id, {
      onSuccess: (r) => setNotice(`Resultado: ${r.result.status}${r.result.response_time_ms !== null ? ` (${Math.round(r.result.response_time_ms)} ms)` : ""}${r.result.error_message ? ` — ${r.result.error_message}` : ""}`),
    });
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <Link to="/monitors" className="underline">← Volver a Monitoreo</Link>
        <Link to={`/events?monitor_id=${m.id}`} className="text-blue-700 dark:text-blue-400 underline">Ver eventos de este monitor</Link>
        <Link to={`/history?monitor_id=${m.id}`} className="text-blue-700 dark:text-blue-400 underline">Ver historial completo</Link>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h2 className="text-2xl font-semibold">{m.name}</h2>
          <StatusBadge status={m.current_status} />
          {m.is_archived && <span className="rounded bg-slate-800 dark:bg-slate-700 px-2 py-0.5 text-xs text-white">Archivado</span>}
          {!m.is_archived && !m.is_enabled && <span className="rounded bg-slate-200 dark:bg-slate-700 px-2 py-0.5 text-xs text-slate-700 dark:text-slate-300">Pausado</span>}
        </div>
        {writer && (
          <div className="flex flex-wrap gap-2">
            {!m.is_archived && <button type="button" disabled={actions.check.isPending} onClick={runCheck} className="rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-1.5 text-sm text-white disabled:opacity-60">{actions.check.isPending ? "Comprobando…" : "Comprobar ahora"}</button>}
            {!m.is_archived && <button type="button" onClick={() => actions.toggle.mutate(m)} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm">{m.is_enabled ? "Pausar" : "Reanudar"}</button>}
            {!m.is_archived && <button type="button" onClick={() => setEditing(true)} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm">Editar</button>}
            {!m.is_archived && <button type="button" onClick={() => setConfirming(true)} className="rounded border border-red-300 dark:border-red-800 px-3 py-1.5 text-sm text-red-700 dark:text-red-300">Archivar</button>}
            {m.is_archived && <button type="button" onClick={() => actions.restore.mutate(m.id)} className="rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-1.5 text-sm text-white">Restaurar</button>}
          </div>
        )}
      </div>
      {notice && <p role="status" className="rounded bg-blue-50 dark:bg-blue-950/40 p-3 text-sm text-blue-800 dark:text-blue-300">{notice}</p>}
      {actions.error && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{actions.error.message}</p>}

      <dl className="grid gap-x-8 gap-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:grid-cols-2 lg:grid-cols-4">
        {rows.map(([k, v]) => (<div key={k}><dt className="text-xs text-slate-500 dark:text-slate-400">{k}</dt><dd className="break-all text-sm">{v}</dd></div>))}
        <div>
          <dt className="text-xs text-slate-500 dark:text-slate-400">Activo asociado</dt>
          <dd className="text-sm">{m.asset_id ? <Link to={`/assets/${m.asset_id}`} className="text-blue-700 dark:text-blue-400 underline">{m.asset_name}</Link> : "—"}</dd>
        </div>
      </dl>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <p className="text-sm text-slate-500 dark:text-slate-400">Comprobaciones (24 h)</p>
          <p className="mt-1 text-2xl font-semibold" data-testid="stat-checks">{stats.data?.checks ?? "—"}</p>
        </div>
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <p className="text-sm text-slate-500 dark:text-slate-400">Disponibilidad (24 h)</p>
          <p className="mt-1 text-2xl font-semibold" data-testid="stat-availability">{stats.data ? formatPercent(stats.data.availability_percent) : "—"}</p>
        </div>
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <p className="text-sm text-slate-500 dark:text-slate-400">Respuesta media (24 h)</p>
          <p className="mt-1 text-2xl font-semibold" data-testid="stat-avg">{stats.data ? formatMs(stats.data.avg_response_ms) : "—"}</p>
        </div>
      </div>

      <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h3 className="mb-3 font-semibold">Tiempo de respuesta (últimas 50 comprobaciones)</h3>
        {chart.data ? <ResponseChart results={chart.data.items} /> : <p className="text-sm text-slate-500 dark:text-slate-400">Cargando…</p>}
      </section>

      <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="font-semibold">Historial de comprobaciones</h3>
          <div>
            <label htmlFor="h-status" className="mr-2 text-xs text-slate-500 dark:text-slate-400">Resultado</label>
            <select id="h-status" value={histStatus} onChange={(e) => { setHistStatus(e.target.value as MonitorStatus | ""); setHistPage(1); }} className="rounded border border-slate-300 dark:border-slate-700 px-2 py-1 text-sm">
              <option value="">Todos</option>
              {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
        </div>
        {history.isPending && <p role="status" className="text-sm text-slate-500 dark:text-slate-400">Cargando historial…</p>}
        {history.error && <p role="alert" className="text-sm text-red-700 dark:text-red-300">No se pudo cargar el historial: {history.error.message}</p>}
        {history.data && history.data.total === 0 && (
          <EmptyState title={histStatus ? "Sin resultados para ese filtro" : "Aún no hay comprobaciones"} hint={histStatus ? undefined : "Aparecerán aquí cuando el monitor se ejecute."} />
        )}
        {history.data && history.data.total > 0 && (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-slate-500 dark:text-slate-400"><tr><th className="py-1">Fecha</th><th>Resultado</th><th>HTTP</th><th>Respuesta</th><th>Duración</th><th>Detalle</th></tr></thead>
                <tbody className="divide-y">
                  {history.data.items.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2">{formatDateTime(r.checked_at)}</td>
                      <td><StatusBadge status={r.status} /></td>
                      <td>{r.http_status ?? "—"}</td>
                      <td>{formatMs(r.response_time_ms)}</td>
                      <td>{formatMs(r.duration_ms)}</td>
                      <td className="max-w-72 truncate" title={r.error_message ?? ""}>{r.error_message ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center justify-between text-sm text-slate-600 dark:text-slate-400">
              <span>{history.data.total} registros</span>
              <div className="flex items-center gap-2">
                <button type="button" onClick={() => setHistPage(histPage - 1)} disabled={histPage <= 1} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 disabled:opacity-40">Anterior</button>
                <span>Página {history.data.page} de {history.data.pages}</span>
                <button type="button" onClick={() => setHistPage(histPage + 1)} disabled={histPage >= history.data.pages} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 disabled:opacity-40">Siguiente</button>
              </div>
            </div>
          </>
        )}
      </section>

      {editing && <MonitorFormDialog monitor={m} onClose={() => setEditing(false)} />}
      {confirming && (
        <ConfirmDialog title="Archivar monitor" confirmLabel="Archivar" busy={actions.archive.isPending} onCancel={() => setConfirming(false)} onConfirm={() => actions.archive.mutate(m.id)}>
          «{m.name}» dejará de comprobarse. Su historial se conserva y podrás restaurarlo (quedará pausado hasta que lo reanudes).
        </ConfirmDialog>
      )}
    </section>
  );
}
