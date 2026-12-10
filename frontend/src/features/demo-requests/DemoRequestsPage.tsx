import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, RotateCcw } from "lucide-react";
import EmptyState from "../../components/EmptyState";
import Pagination from "../../components/Pagination";
import { listDemoRequests, setDemoRequestHandled, type DemoRequest } from "../../services/demoRequests";
import { formatDateTime } from "../../utils/format";

const PAGE_SIZE = 20;
type Status = "" | "pending" | "handled";

export default function DemoRequestsPage() {
  const [status, setStatus] = useState<Status>("pending");
  const [page, setPage] = useState(1);
  const qc = useQueryClient();
  const params = { status, page, page_size: PAGE_SIZE };
  const { data, isPending, error, refetch } = useQuery({
    queryKey: ["demo-requests", params],
    queryFn: () => listDemoRequests(params),
    placeholderData: keepPreviousData,
  });
  const toggle = useMutation({
    mutationFn: (r: DemoRequest) => setDemoRequestHandled(r.id, !r.is_handled),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["demo-requests"] }),
  });

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Solicitudes de demo</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Lo que envían los visitantes desde la página pública.
          {data && ` ${data.pending} pendiente${data.pending === 1 ? "" : "s"}.`}
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <div>
          <label htmlFor="dr-status" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Estado</label>
          <select id="dr-status" value={status} onChange={(e) => { setStatus(e.target.value as Status); setPage(1); }}
            className="rounded border border-slate-300 px-3 py-2 text-sm dark:border-slate-700">
            <option value="pending">Pendientes</option>
            <option value="handled">Atendidas</option>
            <option value="">Todas</option>
          </select>
        </div>
      </div>

      {isPending && <p className="text-slate-500 dark:text-slate-400">Cargando solicitudes…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          No se pudieron cargar las solicitudes: {error.message}{" "}
          <button type="button" onClick={() => refetch()} className="underline">Reintentar</button>
        </div>
      )}
      {data && data.total === 0 && (
        <EmptyState
          title={status === "pending" ? "No hay solicitudes pendientes" : "Todavía no hay solicitudes"}
          hint="Aparecerán aquí cuando alguien complete el formulario «Solicitar demo» de la página de inicio."
        />
      )}
      {data && data.total > 0 && (
        <>
          <ul className="space-y-3">
            {data.items.map((r) => (
              <li key={r.id} className={`rounded-lg border bg-white p-4 dark:bg-slate-900 ${r.is_handled ? "border-slate-200 dark:border-slate-800" : "border-cobalt-500/40 dark:border-cobalt-400/40"}`}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-semibold">
                      {r.name}
                      {r.company && <span className="font-normal text-slate-500 dark:text-slate-400"> de {r.company}</span>}
                    </p>
                    <a href={`mailto:${r.email}?subject=${encodeURIComponent("Demo de PyOps")}`}
                      className="break-all text-sm text-blue-700 underline dark:text-blue-400">{r.email}</a>
                  </div>
                  <div className="flex items-center gap-3 text-sm">
                    <span className="text-slate-500 dark:text-slate-400">{formatDateTime(r.created_at)}</span>
                    <button
                      type="button"
                      onClick={() => toggle.mutate(r)}
                      disabled={toggle.isPending && toggle.variables?.id === r.id}
                      aria-label={r.is_handled ? `Marcar como pendiente la solicitud de ${r.name}` : `Marcar como atendida la solicitud de ${r.name}`}
                      className="flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      {r.is_handled ? <><RotateCcw size={14} /> Marcar pendiente</> : <><Check size={14} /> Marcar atendida</>}
                    </button>
                  </div>
                </div>
                <p className="mt-3 whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">{r.message}</p>
                {r.is_handled && r.handled_at && (
                  <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">Atendida el {formatDateTime(r.handled_at)}</p>
                )}
              </li>
            ))}
          </ul>
          <Pagination page={page} pages={data.pages} total={data.total} pageSize={PAGE_SIZE} onPage={setPage} />
        </>
      )}
    </section>
  );
}
