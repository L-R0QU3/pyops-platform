import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import ConfirmDialog from "../../components/ConfirmDialog";
import EmptyState from "../../components/EmptyState";
import { useDebouncedValue } from "../../hooks/useDebouncedValue";
import { listAssets, listAssetTypes, STATUS_LABELS, type Asset, type AssetStatus, type SortField } from "../../services/assets";
import { canWrite } from "../../utils/permissions";
import { useAuth } from "../auth/context";
import AssetFormDialog from "./AssetFormDialog";
import { useAssetMutations } from "./useAssetMutations";

const PAGE_SIZE = 20;

const STATUS_STYLES: Record<AssetStatus, string> = {
  active: "bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-300",
  in_repair: "bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-300",
  retired: "bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300",
};

export function AssetStatusBadge({ status }: { status: AssetStatus }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_STYLES[status]}`}>{STATUS_LABELS[status]}</span>;
}

function SortTh({ field, sort, order, onToggle, children }: {
  field: SortField; sort: SortField; order: "asc" | "desc"; onToggle: (f: SortField) => void; children: string;
}) {
  return (
    <th aria-sort={sort === field ? (order === "asc" ? "ascending" : "descending") : "none"} className="p-3">
      <button type="button" onClick={() => onToggle(field)} className="font-medium hover:underline">
        {children}{sort === field ? (order === "asc" ? " ▲" : " ▼") : ""}
      </button>
    </th>
  );
}

export default function AssetsPage() {
  const { user } = useAuth();
  const writer = canWrite(user);
  const [search, setSearch] = useState("");
  const q = useDebouncedValue(search.trim(), 300);
  const [assetType, setAssetType] = useState("");
  const [status, setStatus] = useState<AssetStatus | "">("");
  const [archived, setArchived] = useState(false);
  const [sort, setSort] = useState<SortField>("name");
  const [order, setOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<{ asset: Asset | null } | null>(null);
  const [toArchive, setToArchive] = useState<Asset | null>(null);

  const params = { q, asset_type: assetType, status, archived, sort, order, page, page_size: PAGE_SIZE };
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["assets", params],
    queryFn: () => listAssets(params),
    placeholderData: keepPreviousData,
  });
  const { data: types = [] } = useQuery({ queryKey: ["asset-types"], queryFn: listAssetTypes });
  const { archive, restore } = useAssetMutations(() => setToArchive(null));

  const filtersActive = q !== "" || assetType !== "" || status !== "";
  const resetPage = () => setPage(1);
  const clearFilters = () => { setSearch(""); setAssetType(""); setStatus(""); resetPage(); };
  const toggleSort = (field: SortField) => {
    if (sort === field) setOrder(order === "asc" ? "desc" : "asc");
    else { setSort(field); setOrder("asc"); }
    resetPage();
  };
  const first = data && data.total > 0 ? (data.page - 1) * data.page_size + 1 : 0;
  const last = data ? Math.min(data.page * data.page_size, data.total) : 0;
  const field = "rounded border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm";

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-semibold">Activos TI</h2>
        {writer && (
          <button type="button" onClick={() => setForm({ asset: null })} className="flex items-center gap-1 rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-2 text-sm text-white">
            <Plus size={16} /> Nuevo activo
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
        <div className="min-w-56 flex-1">
          <label htmlFor="f-search" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Buscar</label>
          <input id="f-search" type="search" placeholder="Nombre, código, serie, IP, responsable…" value={search}
            onChange={(e) => { setSearch(e.target.value); resetPage(); }} className={`${field} w-full`} />
        </div>
        <div>
          <label htmlFor="f-type" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Tipo</label>
          <select id="f-type" value={assetType} onChange={(e) => { setAssetType(e.target.value); resetPage(); }} className={field}>
            <option value="">Todos</option>
            {types.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-status" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Estado</label>
          <select id="f-status" value={status} onChange={(e) => { setStatus(e.target.value as AssetStatus | ""); resetPage(); }} className={field}>
            <option value="">Todos</option>
            {(Object.keys(STATUS_LABELS) as AssetStatus[]).map((s) => <option key={s} value={s}>{STATUS_LABELS[s]}</option>)}
          </select>
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={archived} onChange={(e) => { setArchived(e.target.checked); resetPage(); }} /> Ver archivados
        </label>
        {filtersActive && <button type="button" onClick={clearFilters} className="pb-2 text-sm underline">Limpiar filtros</button>}
      </div>

      {isPending && <p role="status" className="text-slate-500 dark:text-slate-400">Cargando activos…</p>}
      {error && (
        <div role="alert" className="rounded border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-sm text-red-700 dark:text-red-300">
          No se pudieron cargar los activos: {error.message}
          <button type="button" onClick={() => refetch()} disabled={isFetching} className="ml-3 underline">Reintentar</button>
        </div>
      )}
      {(archive.error || restore.error) && (
        <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{(archive.error ?? restore.error)?.message}</p>
      )}

      {data && data.total === 0 && (
        filtersActive ? (
          <EmptyState title="Sin resultados para los filtros aplicados" hint="Prueba con otra búsqueda o limpia los filtros." />
        ) : archived ? (
          <EmptyState title="No hay activos archivados" />
        ) : (
          <EmptyState title="Aún no hay activos registrados" hint={writer ? "Crea el primero con «Nuevo activo»." : "Un técnico o administrador puede registrarlos."} />
        )
      )}

      {data && data.total > 0 && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400">
                <tr>
                  <SortTh field="name" sort={sort} order={order} onToggle={toggleSort}>Nombre</SortTh>
                  <SortTh field="inventory_code" sort={sort} order={order} onToggle={toggleSort}>Código</SortTh>
                  <SortTh field="asset_type" sort={sort} order={order} onToggle={toggleSort}>Tipo</SortTh>
                  <th>Responsable</th>
                  <th>Ubicación</th>
                  <SortTh field="status" sort={sort} order={order} onToggle={toggleSort}>Estado</SortTh>
                  <th className="pr-3 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.items.map((a) => (
                  <tr key={a.id}>
                    <td className="p-3"><Link to={`/assets/${a.id}`} className="font-medium text-blue-700 dark:text-blue-400 hover:underline">{a.name}</Link></td>
                    <td>{a.inventory_code}</td>
                    <td>{a.asset_type}</td>
                    <td>{a.responsible ?? "—"}</td>
                    <td>{a.location ?? "—"}</td>
                    <td><AssetStatusBadge status={a.status} /></td>
                    <td className="space-x-2 pr-3 text-right">
                      {writer && !a.is_archived && <button type="button" aria-label={`Editar ${a.name}`} onClick={() => setForm({ asset: a })} className="underline">Editar</button>}
                      {writer && !a.is_archived && <button type="button" aria-label={`Archivar ${a.name}`} onClick={() => setToArchive(a)} className="text-red-600 dark:text-red-400 underline">Archivar</button>}
                      {writer && a.is_archived && <button type="button" aria-label={`Restaurar ${a.name}`} onClick={() => restore.mutate(a.id)} className="underline">Restaurar</button>}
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

      {form && <AssetFormDialog asset={form.asset} onClose={() => setForm(null)} />}
      {toArchive && (
        <ConfirmDialog title="Archivar activo" confirmLabel="Archivar" busy={archive.isPending} onCancel={() => setToArchive(null)} onConfirm={() => archive.mutate(toArchive.id)}>
          «{toArchive.name}» ({toArchive.inventory_code}) dejará de aparecer en el listado principal. Su información y su historial se conservan y podrás restaurarlo. Sus monitores asociados se pausarán y, al restaurar el activo, seguirán pausados hasta que los reanudes.
        </ConfirmDialog>
      )}
    </section>
  );
}
