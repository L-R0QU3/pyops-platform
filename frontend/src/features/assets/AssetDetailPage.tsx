import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import ConfirmDialog from "../../components/ConfirmDialog";
import EmptyState from "../../components/EmptyState";
import { getAsset, getAssetHistory, STATUS_LABELS, type AssetHistoryEntry } from "../../services/assets";
import { formatDateTime } from "../../utils/format";
import { canWrite } from "../../utils/permissions";
import { useAuth } from "../auth/context";
import { AssetStatusBadge } from "./AssetsPage";
import AssetFormDialog from "./AssetFormDialog";
import { ACTION_LABELS, FIELD_LABELS } from "./labels";
import { useAssetMutations } from "./useAssetMutations";

function display(field: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (field === "status" && typeof value === "string") return STATUS_LABELS[value as keyof typeof STATUS_LABELS] ?? value;
  return String(value);
}

function HistoryItem({ entry }: { entry: AssetHistoryEntry }) {
  const changes = entry.details?.changes;
  return (
    <li className="py-3 text-sm">
      <p>
        <span className="font-medium">{ACTION_LABELS[entry.action] ?? entry.action}</span>
        <span className="text-slate-500 dark:text-slate-400"> · {entry.user_name ?? "Usuario eliminado"} · {formatDateTime(entry.created_at)}</span>
      </p>
      {changes && (
        <ul className="mt-1 list-disc pl-5 text-slate-600 dark:text-slate-400">
          {Object.entries(changes).map(([field, c]) => (
            <li key={field}>{FIELD_LABELS[field] ?? field}: {display(field, c.from)} → {display(field, c.to)}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

export default function AssetDetailPage() {
  const id = Number(useParams().id);
  const { user } = useAuth();
  const writer = canWrite(user);
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const valid = Number.isInteger(id) && id > 0;

  const asset = useQuery({ queryKey: ["asset", id], queryFn: () => getAsset(id), enabled: valid });
  const history = useQuery({ queryKey: ["asset-history", id], queryFn: () => getAssetHistory(id), enabled: valid && asset.isSuccess });
  const { archive, restore } = useAssetMutations(() => setConfirming(false));

  if (!valid || asset.error) {
    return (
      <section role="alert" className="space-y-2">
        <h2 className="text-2xl font-semibold">Activo no disponible</h2>
        <p className="text-slate-500 dark:text-slate-400">{valid ? (asset.error as Error).message : "Identificador de activo inválido"}</p>
        <Link to="/assets" className="underline">Volver a Activos TI</Link>
      </section>
    );
  }
  if (asset.isPending) return <p role="status" className="text-slate-500 dark:text-slate-400">Cargando activo…</p>;

  const a = asset.data;
  const rows: [string, string][] = [
    ["Código de inventario", a.inventory_code], ["Tipo", a.asset_type], ["Fabricante", a.manufacturer ?? "—"],
    ["Modelo", a.model ?? "—"], ["N.º de serie", a.serial_number ?? "—"], ["Dirección IP", a.ip_address ?? "—"],
    ["Sistema operativo", a.operating_system ?? "—"], ["Ubicación", a.location ?? "—"], ["Responsable", a.responsible ?? "—"],
    ["Fecha de adquisición", a.acquisition_date ?? "—"], ["Garantía hasta", a.warranty_until ?? "—"],
    ["Creado", formatDateTime(a.created_at)], ["Última modificación", formatDateTime(a.updated_at)],
  ];

  return (
    <section className="space-y-6">
      <Link to="/assets" className="text-sm underline">← Volver a Activos TI</Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h2 className="text-2xl font-semibold">{a.name}</h2>
          <AssetStatusBadge status={a.status} />
          {a.is_archived && <span className="rounded bg-slate-800 dark:bg-slate-700 px-2 py-0.5 text-xs text-white">Archivado</span>}
        </div>
        {writer && (
          <div className="flex gap-2">
            {!a.is_archived && <button type="button" onClick={() => setEditing(true)} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm">Editar</button>}
            {!a.is_archived && <button type="button" onClick={() => setConfirming(true)} className="rounded border border-red-300 dark:border-red-800 px-3 py-1.5 text-sm text-red-700 dark:text-red-300">Archivar</button>}
            {a.is_archived && <button type="button" onClick={() => restore.mutate(a.id)} className="rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-1.5 text-sm text-white">Restaurar</button>}
          </div>
        )}
      </div>
      {(archive.error || restore.error) && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{(archive.error ?? restore.error)?.message}</p>}

      <dl className="grid gap-x-8 gap-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:grid-cols-2 lg:grid-cols-3">
        {rows.map(([k, v]) => (
          <div key={k}><dt className="text-xs text-slate-500 dark:text-slate-400">{k}</dt><dd className="text-sm">{v}</dd></div>
        ))}
        <div className="sm:col-span-2 lg:col-span-3"><dt className="text-xs text-slate-500 dark:text-slate-400">Observaciones</dt><dd className="whitespace-pre-wrap text-sm">{a.notes ?? "—"}</dd></div>
      </dl>

      <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h3 className="mb-2 font-semibold">Historial</h3>
        {history.isPending && <p role="status" className="text-sm text-slate-500 dark:text-slate-400">Cargando historial…</p>}
        {history.error && <p role="alert" className="text-sm text-red-700 dark:text-red-300">No se pudo cargar el historial: {history.error.message}</p>}
        {history.data && history.data.length === 0 && <EmptyState title="Sin movimientos registrados" />}
        {history.data && history.data.length > 0 && <ul className="divide-y">{history.data.map((e) => <HistoryItem key={e.id} entry={e} />)}</ul>}
      </section>

      {editing && <AssetFormDialog asset={a} onClose={() => setEditing(false)} />}
      {confirming && (
        <ConfirmDialog title="Archivar activo" confirmLabel="Archivar" busy={archive.isPending} onCancel={() => setConfirming(false)} onConfirm={() => archive.mutate(a.id)}>
          «{a.name}» dejará de aparecer en el listado principal. Su información y su historial se conservan y podrás restaurarlo. Sus monitores asociados se pausarán y, al restaurar el activo, seguirán pausados hasta que los reanudes.
        </ConfirmDialog>
      )}
    </section>
  );
}
