import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import EmptyState from "../../components/EmptyState";
import Pagination from "../../components/Pagination";
import StatusBadge from "../../components/StatusBadge";
import { useMonitorOptions } from "../../hooks/useMonitorOptions";
import { RANGE_LABELS, listHistory, type RangePreset } from "../../services/incidents";
import type { MonitorStatus } from "../../services/monitors";
import { formatDateTime, formatMs } from "../../utils/format";

const PAGE_SIZE = 20;
const STATUSES: MonitorStatus[] = ["ONLINE", "OFFLINE", "WARNING", "UNKNOWN"];

export default function HistoryPage() {
  const [sp] = useSearchParams();
  const monitors = useMonitorOptions();
  const [monitorId, setMonitorId] = useState(sp.get("monitor_id") ?? "");
  const [status, setStatus] = useState<MonitorStatus | "">("");
  const [range, setRange] = useState<RangePreset>("24h");
  const [page, setPage] = useState(1);

  const params = { monitor_id: monitorId, status, range, page, page_size: PAGE_SIZE };
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["history", params],
    queryFn: () => listHistory(params),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });
  const filtersActive = monitorId !== "" || status !== "";
  const clear = () => { setMonitorId(""); setStatus(""); setPage(1); };
  const field = "rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm";

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Historial</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">Todas las comprobaciones de todos los monitores, de la más reciente a la más antigua.</p>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
        <div>
          <label htmlFor="h-monitor" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Monitor</label>
          <select id="h-monitor" value={monitorId} onChange={(e) => { setMonitorId(e.target.value); setPage(1); }} className={field}>
            <option value="">Todos</option>
            {monitors.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="h-status" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Resultado</label>
          <select id="h-status" value={status} onChange={(e) => { setStatus(e.target.value as MonitorStatus | ""); setPage(1); }} className={field}>
            <option value="">Todos</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="h-range" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Período</label>
          <select id="h-range" value={range} onChange={(e) => { setRange(e.target.value as RangePreset); setPage(1); }} className={field}>
            {(Object.keys(RANGE_LABELS) as RangePreset[]).map((r) => <option key={r} value={r}>{RANGE_LABELS[r]}</option>)}
          </select>
        </div>
        {filtersActive && <button type="button" onClick={clear} className="pb-2 text-sm underline">Limpiar filtros</button>}
      </div>

      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando historial…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudo cargar el historial: {error.message}
          <button type="button" onClick={() => refetch()} disabled={isFetching} className="ml-3 underline">Reintentar</button>
        </div>
      )}

      {data && data.total === 0 && (
        filtersActive || range !== "all"
          ? <EmptyState title="Sin comprobaciones para los filtros aplicados" hint="Amplía el período o limpia los filtros." />
          : <EmptyState title="Aún no hay comprobaciones" hint="Aparecerán cuando los monitores empiecen a ejecutarse." />
      )}

      {data && data.total > 0 && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400">
                <tr><th className="p-3">Fecha</th><th>Monitor</th><th>Resultado</th><th>HTTP</th><th>Respuesta</th><th>Duración</th><th>Detalle</th></tr>
              </thead>
              <tbody className="divide-y">
                {data.items.map((r) => (
                  <tr key={r.id}>
                    <td className="whitespace-nowrap p-3">{formatDateTime(r.checked_at)}</td>
                    <td><Link to={`/monitors/${r.monitor_id}`} className="text-blue-700 dark:text-blue-400 hover:underline">{r.monitor_name}</Link></td>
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
          <Pagination page={data.page} pages={data.pages} total={data.total} pageSize={data.page_size} onPage={setPage} />
        </>
      )}
    </section>
  );
}
