import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import EmptyState from "../../components/EmptyState";
import Pagination from "../../components/Pagination";
import { getAuditFilters, listAudit } from "../../services/audit";
import { RANGE_LABELS, type RangePreset } from "../../services/incidents";
import { listUsers } from "../../services/users";
import { formatDateTime } from "../../utils/format";

const PAGE_SIZE = 20;

export default function AuditPage() {
  const [actor, setActor] = useState("");
  const [action, setAction] = useState("");
  const [entityType, setEntityType] = useState("");
  const [range, setRange] = useState<RangePreset>("7d");
  const [page, setPage] = useState(1);

  const { data: filters } = useQuery({ queryKey: ["audit-filters"], queryFn: getAuditFilters, staleTime: 60_000 });
  const { data: users } = useQuery({ queryKey: ["users"], queryFn: listUsers, staleTime: 60_000 });
  const params = { actor, action, entity_type: entityType, range, page, page_size: PAGE_SIZE };
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["audit", params],
    queryFn: () => listAudit(params),
    placeholderData: keepPreviousData,
    refetchInterval: 30_000,
  });
  const filtersActive = actor !== "" || action !== "" || entityType !== "";
  const clear = () => { setActor(""); setAction(""); setEntityType(""); setPage(1); };
  const field = "rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm";

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Auditoría</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">Registro de las acciones de usuarios y del sistema. Nunca incluye contraseñas ni tokens.</p>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
        <div>
          <label htmlFor="au-actor" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Usuario</label>
          <select id="au-actor" value={actor} onChange={(e) => { setActor(e.target.value); setPage(1); }} className={field}>
            <option value="">Todos</option>
            <option value="system">Sistema</option>
            {users?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="au-action" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Acción</label>
          <select id="au-action" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} className={field}>
            <option value="">Todas</option>
            {filters?.actions.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="au-entity" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Entidad</label>
          <select id="au-entity" value={entityType} onChange={(e) => { setEntityType(e.target.value); setPage(1); }} className={field}>
            <option value="">Todas</option>
            {filters?.entity_types.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="au-range" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Período</label>
          <select id="au-range" value={range} onChange={(e) => { setRange(e.target.value as RangePreset); setPage(1); }} className={field}>
            {(Object.keys(RANGE_LABELS) as RangePreset[]).map((r) => <option key={r} value={r}>{RANGE_LABELS[r]}</option>)}
          </select>
        </div>
        {filtersActive && <button type="button" onClick={clear} className="pb-2 text-sm underline">Limpiar filtros</button>}
      </div>

      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando auditoría…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudo cargar la auditoría: {error.message}
          <button type="button" onClick={() => refetch()} disabled={isFetching} className="ml-3 underline">Reintentar</button>
        </div>
      )}
      {data && data.total === 0 && (
        <EmptyState title={filtersActive || range !== "all" ? "Sin registros para los filtros aplicados" : "Aún no hay registros"} hint="Prueba con otro período o limpia los filtros." />
      )}
      {data && data.total > 0 && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400"><tr><th className="p-3">Fecha</th><th>Usuario</th><th>Acción</th><th>Entidad</th><th>Detalles</th></tr></thead>
              <tbody className="divide-y">
                {data.items.map((e) => (
                  <tr key={e.id} className="align-top">
                    <td className="whitespace-nowrap p-3">{formatDateTime(e.created_at)}</td>
                    <td>{e.user_name ? <>{e.user_name}<span className="block text-xs text-slate-500 dark:text-slate-400">{e.user_email}</span></> : <span className="rounded bg-slate-200 dark:bg-slate-700 px-2 py-0.5 text-xs font-medium text-slate-700 dark:text-slate-300">Sistema</span>}</td>
                    <td className="font-medium">{e.action_label}</td>
                    <td>{e.entity_type ? `${e.entity_type}${e.entity_id ? ` #${e.entity_id}` : ""}` : "—"}</td>
                    <td className="max-w-md">
                      {e.details ? <details><summary className="cursor-pointer text-xs text-blue-700 dark:text-blue-400">Ver detalles</summary><pre className="mt-1 max-h-48 overflow-auto rounded bg-slate-50 dark:bg-slate-800/50 p-2 text-xs">{JSON.stringify(e.details, null, 2)}</pre></details> : "—"}
                    </td>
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
