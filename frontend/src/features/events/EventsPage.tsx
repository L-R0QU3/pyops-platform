import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import EmptyState from "../../components/EmptyState";
import Pagination from "../../components/Pagination";
import StatusBadge from "../../components/StatusBadge";
import { useMonitorOptions } from "../../hooks/useMonitorOptions";
import { EVENT_LABELS, RANGE_LABELS, listEvents, type EventType, type RangePreset } from "../../services/incidents";
import { formatDateTime } from "../../utils/format";

const PAGE_SIZE = 20;

export default function EventsPage() {
  const [sp] = useSearchParams();
  const monitors = useMonitorOptions();
  const [monitorId, setMonitorId] = useState(sp.get("monitor_id") ?? "");
  const [eventType, setEventType] = useState<EventType | "">("");
  const [range, setRange] = useState<RangePreset>("all");
  const [page, setPage] = useState(1);

  const params = { monitor_id: monitorId, event_type: eventType, range, page, page_size: PAGE_SIZE };
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["events", params],
    queryFn: () => listEvents(params),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });
  const filtersActive = monitorId !== "" || eventType !== "" || range !== "all";
  const clear = () => { setMonitorId(""); setEventType(""); setRange("all"); setPage(1); };
  const field = "rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm";

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Eventos</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">Se registra un evento solo cuando el estado de un servicio cambia, no en cada comprobación fallida.</p>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
        <div>
          <label htmlFor="e-monitor" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Monitor</label>
          <select id="e-monitor" value={monitorId} onChange={(e) => { setMonitorId(e.target.value); setPage(1); }} className={field}>
            <option value="">Todos</option>
            {monitors.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="e-type" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Tipo de evento</label>
          <select id="e-type" value={eventType} onChange={(e) => { setEventType(e.target.value as EventType | ""); setPage(1); }} className={field}>
            <option value="">Todos</option>
            {(Object.keys(EVENT_LABELS) as EventType[]).map((t) => <option key={t} value={t}>{EVENT_LABELS[t]}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="e-range" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Período</label>
          <select id="e-range" value={range} onChange={(e) => { setRange(e.target.value as RangePreset); setPage(1); }} className={field}>
            {(Object.keys(RANGE_LABELS) as RangePreset[]).map((r) => <option key={r} value={r}>{RANGE_LABELS[r]}</option>)}
          </select>
        </div>
        {filtersActive && <button type="button" onClick={clear} className="pb-2 text-sm underline">Limpiar filtros</button>}
      </div>

      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando eventos…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudieron cargar los eventos: {error.message}
          <button type="button" onClick={() => refetch()} disabled={isFetching} className="ml-3 underline">Reintentar</button>
        </div>
      )}

      {data && data.total === 0 && (
        filtersActive
          ? <EmptyState title="Sin eventos para los filtros aplicados" hint="Prueba con otro período o limpia los filtros." />
          : <EmptyState title="Aún no hay eventos" hint="Aparecerán cuando un servicio cambie de estado (cae, se recupera o presenta una advertencia)." />
      )}

      {data && data.total > 0 && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400">
                <tr><th className="p-3">Fecha</th><th>Monitor</th><th>Evento</th><th>Cambio de estado</th><th>Detalle</th></tr>
              </thead>
              <tbody className="divide-y">
                {data.items.map((e) => (
                  <tr key={e.id}>
                    <td className="whitespace-nowrap p-3">{formatDateTime(e.created_at)}</td>
                    <td>{e.monitor_id ? <Link to={`/monitors/${e.monitor_id}`} className="text-blue-700 dark:text-blue-400 hover:underline">{e.monitor_name}</Link> : "Monitor eliminado"}</td>
                    <td className="font-medium">{EVENT_LABELS[e.event_type]}</td>
                    <td className="whitespace-nowrap">
                      {e.previous_status && e.new_status ? (
                        <span className="inline-flex items-center gap-1"><StatusBadge status={e.previous_status} /> → <StatusBadge status={e.new_status} /></span>
                      ) : "—"}
                    </td>
                    <td className="max-w-md">{e.message}</td>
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
