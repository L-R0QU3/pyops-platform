import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { CheckCheck } from "lucide-react";
import EmptyState from "../../components/EmptyState";
import Pagination from "../../components/Pagination";
import SeverityBadge from "../../components/SeverityBadge";
import { useMonitorOptions } from "../../hooks/useMonitorOptions";
import { listAlerts, markAllRead, setAlertRead, type Alert, type Severity } from "../../services/incidents";
import { formatDateTime } from "../../utils/format";
import { canWrite } from "../../utils/permissions";
import { useAuth } from "../auth/context";

const PAGE_SIZE = 20;
const SEVERITIES: Severity[] = ["CRITICAL", "WARNING", "INFO"];

export default function AlertsPage() {
  const { user } = useAuth();
  const writer = canWrite(user);
  const qc = useQueryClient();
  const monitors = useMonitorOptions();
  const [read, setRead] = useState<"" | "unread" | "read">("");
  const [severity, setSeverity] = useState<Severity | "">("");
  const [monitorId, setMonitorId] = useState("");
  const [page, setPage] = useState(1);

  const params = { read, severity, monitor_id: monitorId, page, page_size: PAGE_SIZE };
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["alerts", params],
    queryFn: () => listAlerts(params),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });

  const refresh = () => Promise.all([
    qc.invalidateQueries({ queryKey: ["alerts"] }),
    qc.invalidateQueries({ queryKey: ["alerts-unread"] }),
    qc.invalidateQueries({ queryKey: ["dashboard-summary"] }),
  ]);
  const toggle = useMutation({ mutationFn: (a: Alert) => setAlertRead(a.id, !a.is_read), onSuccess: refresh });
  const markAll = useMutation({ mutationFn: () => markAllRead({ severity, monitor_id: monitorId }), onSuccess: refresh });

  const scoped = severity !== "" || monitorId !== "";
  const filtersActive = read !== "" || scoped;
  const clear = () => { setRead(""); setSeverity(""); setMonitorId(""); setPage(1); };
  const field = "rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm";
  const error2 = toggle.error ?? markAll.error;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Alertas</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">Notificaciones internas generadas por los cambios de estado de los servicios.</p>
        </div>
        {writer && (
          <button type="button" onClick={() => markAll.mutate()} disabled={markAll.isPending} className="flex items-center gap-1 rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-60">
            <CheckCheck size={16} /> {scoped ? "Marcar como leídas (filtro actual)" : "Marcar todas como leídas"}
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
        <div>
          <label htmlFor="a-read" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Estado</label>
          <select id="a-read" value={read} onChange={(e) => { setRead(e.target.value as "" | "unread" | "read"); setPage(1); }} className={field}>
            <option value="">Todas</option>
            <option value="unread">No leídas</option>
            <option value="read">Leídas</option>
          </select>
        </div>
        <div>
          <label htmlFor="a-sev" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Severidad</label>
          <select id="a-sev" value={severity} onChange={(e) => { setSeverity(e.target.value as Severity | ""); setPage(1); }} className={field}>
            <option value="">Todas</option>
            {SEVERITIES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="a-monitor" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Monitor</label>
          <select id="a-monitor" value={monitorId} onChange={(e) => { setMonitorId(e.target.value); setPage(1); }} className={field}>
            <option value="">Todos</option>
            {monitors.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </div>
        {filtersActive && <button type="button" onClick={clear} className="pb-2 text-sm underline">Limpiar filtros</button>}
      </div>

      {error2 && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{error2.message}</p>}
      {markAll.isSuccess && <p role="status" className="rounded bg-blue-50 dark:bg-blue-950/40 p-3 text-sm text-blue-800 dark:text-blue-300">{markAll.data.updated === 0 ? "No había alertas sin leer en ese filtro." : `${markAll.data.updated} alerta(s) marcada(s) como leída(s).`}</p>}
      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando alertas…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudieron cargar las alertas: {error.message}
          <button type="button" onClick={() => refetch()} disabled={isFetching} className="ml-3 underline">Reintentar</button>
        </div>
      )}

      {data && data.total === 0 && (
        filtersActive
          ? <EmptyState title="Sin alertas para los filtros aplicados" hint="Prueba con otros filtros o límpialos." />
          : <EmptyState title="No hay alertas" hint="Todo en orden: se generan cuando un servicio cae, se recupera o presenta una advertencia." />
      )}

      {data && data.total > 0 && (
        <>
          <ul className="space-y-2">
            {data.items.map((a) => (
              <li key={a.id} className={`rounded-lg border p-4 ${a.is_read ? "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900" : "border-blue-200 bg-blue-50 dark:border-blue-900 dark:bg-blue-950/40"}`}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <p className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={a.severity} />
                      <span className={a.is_read ? "font-medium" : "font-semibold"}>{a.title}</span>
                      {!a.is_read && <span className="rounded bg-blue-600 px-1.5 py-0.5 text-xs text-white">No leída</span>}
                    </p>
                    {a.description && <p className="text-sm text-slate-700 dark:text-slate-300">{a.description}</p>}
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {formatDateTime(a.created_at)}
                      {a.monitor_id && <> · <Link to={`/monitors/${a.monitor_id}`} className="text-blue-700 dark:text-blue-400 underline">Ver monitor</Link></>}
                    </p>
                  </div>
                  {writer && (
                    <button type="button" aria-label={`${a.is_read ? "Marcar como no leída" : "Marcar como leída"}: ${a.title}`} disabled={toggle.isPending && toggle.variables?.id === a.id}
                      onClick={() => toggle.mutate(a)} className="whitespace-nowrap rounded border border-slate-300 dark:border-slate-700 px-3 py-1 text-sm hover:bg-white dark:hover:bg-slate-800 disabled:opacity-60">
                      {a.is_read ? "Marcar como no leída" : "Marcar como leída"}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          <Pagination page={data.page} pages={data.pages} total={data.total} pageSize={data.page_size} onPage={setPage} />
        </>
      )}
    </section>
  );
}
