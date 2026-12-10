import { useQuery } from "@tanstack/react-query";
import { Activity, Bell, Boxes, CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import EmptyState from "../../components/EmptyState";
import StatusBadge from "../../components/StatusBadge";
import { getHealth } from "../../services/api";
import { getDashboardSummary } from "../../services/dashboard";
import { formatDateTime, formatPercent } from "../../utils/format";
import AvailabilityChart from "./AvailabilityChart";

function StatCard({ label, value, icon, hint }: { label: string; value: ReactNode; icon: ReactNode; hint?: string }) {
  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
      <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
        <span className="text-sm">{label}</span>
        {icon}
      </div>
      <p className="mt-2 text-2xl font-semibold" data-testid={`stat-${label}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{hint}</p>}
    </div>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
      <h3 className="mb-3 font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function SystemStatus() {
  const { data, error } = useQuery({ queryKey: ["health"], queryFn: getHealth, refetchInterval: 60_000 });
  if (error) return <p role="alert" className="text-sm text-red-600 dark:text-red-400">No se pudo contactar la API: {error.message}</p>;
  if (!data) return <p className="text-sm text-slate-500 dark:text-slate-400">Comprobando API…</p>;
  return <p className="text-sm text-green-700 dark:text-green-400">API: {data.status} · Base de datos: {data.database} · Entorno: {data.environment}</p>;
}

export default function DashboardPage() {
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: getDashboardSummary,
    refetchInterval: 30_000,
  });

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Dashboard</h2>
        <SystemStatus />
      </div>

      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando indicadores…</p>}

      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudieron cargar los indicadores: {error.message}
          <button type="button" onClick={() => refetch()} disabled={isFetching} className="ml-3 underline">Reintentar</button>
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatCard label="Equipos registrados" value={data.totals.assets} icon={<Boxes size={18} />} />
            <StatCard label="Servicios monitoreados" value={data.totals.monitors} icon={<Activity size={18} />}
              hint={data.totals.monitors_disabled ? `${data.totals.monitors_disabled} deshabilitados` : undefined} />
            <StatCard label="Servicios disponibles" value={data.totals.monitors_online} icon={<CheckCircle2 size={18} />}
              hint={data.totals.monitors_warning ? `${data.totals.monitors_warning} con advertencia` : undefined} />
            <StatCard label="Servicios fuera de servicio" value={data.totals.monitors_offline} icon={<XCircle size={18} />} />
            <StatCard label="Disponibilidad (24 h)" value={formatPercent(data.availability_percent)} icon={<Activity size={18} />}
              hint={data.availability_percent === null ? "Sin comprobaciones" : undefined} />
            <StatCard label="Comprobaciones (24 h)" value={data.totals.checks_24h} icon={<CheckCircle2 size={18} />}
              hint={`${data.totals.checks_total} en total`} />
            <StatCard label="Incidentes (24 h)" value={data.totals.incidents_24h} icon={<ShieldAlert size={18} />} />
            <StatCard label="Alertas sin leer" value={data.totals.alerts_unread} icon={<Bell size={18} />} />
          </div>

          <Panel title="Disponibilidad por hora (últimas 24 h)">
            <AvailabilityChart series={data.availability_series} />
          </Panel>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Estado de los servicios">
              {data.monitors.length === 0 ? (
                <EmptyState title="No hay servicios monitoreados" hint="Se podrán registrar desde la sección Monitoreo." />
              ) : (
                <ul className="divide-y">
                  {data.monitors.map((m) => (
                    <li key={m.id} className="flex items-center justify-between py-2 text-sm">
                      <span>{m.name} <span className="text-slate-400 dark:text-slate-500">({m.check_type})</span>{!m.is_enabled && <span className="ml-1 text-slate-400 dark:text-slate-500">· deshabilitado</span>}</span>
                      <StatusBadge status={m.current_status} />
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel title="Eventos recientes">
              {data.recent_events.length === 0 ? (
                <EmptyState title="Sin eventos registrados" hint="Aquí verás las caídas y recuperaciones de servicios." />
              ) : (
                <ul className="divide-y">
                  {data.recent_events.map((e) => (
                    <li key={e.id} className="py-2 text-sm">
                      <p>{e.message}</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">{e.monitor_name ?? "Monitor eliminado"} · {formatDateTime(e.created_at)}</p>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>

          <Panel title="Últimas comprobaciones">
            {data.latest_checks.length === 0 ? (
              <EmptyState title="Aún no se ha ejecutado ninguna comprobación" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-slate-500 dark:text-slate-400">
                    <tr><th className="py-1">Servicio</th><th>Resultado</th><th>HTTP</th><th>Respuesta</th><th>Fecha</th></tr>
                  </thead>
                  <tbody className="divide-y">
                    {data.latest_checks.map((c) => (
                      <tr key={c.id}>
                        <td className="py-2">{c.monitor_name}</td>
                        <td><StatusBadge status={c.status} /></td>
                        <td>{c.http_status ?? "—"}</td>
                        <td>{c.response_time_ms === null ? "—" : `${Math.round(c.response_time_ms)} ms`}</td>
                        <td>{formatDateTime(c.checked_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </section>
  );
}
