import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createAsset, listAssetTypes, STATUS_LABELS, updateAsset, type Asset, type AssetInput, type AssetStatus } from "../../services/assets";
import { TYPE_SUGGESTIONS } from "./labels";

interface Props {
  asset: Asset | null; // null = crear
  onClose: () => void;
}

const nullIfEmpty = (v: string) => (v.trim() === "" ? null : v.trim());

function FieldError({ message }: { message?: string }) {
  return message ? <p className="mt-1 text-sm text-red-600 dark:text-red-400">{message}</p> : null;
}

export default function AssetFormDialog({ asset, onClose }: Props) {
  const qc = useQueryClient();
  const editing = asset !== null;
  const { data: knownTypes = [] } = useQuery({ queryKey: ["asset-types"], queryFn: listAssetTypes });
  const types = Array.from(new Set([...knownTypes, ...TYPE_SUGGESTIONS]));

  const [f, setF] = useState({
    name: asset?.name ?? "",
    inventory_code: asset?.inventory_code ?? "",
    asset_type: asset?.asset_type ?? "",
    manufacturer: asset?.manufacturer ?? "",
    model: asset?.model ?? "",
    serial_number: asset?.serial_number ?? "",
    ip_address: asset?.ip_address ?? "",
    operating_system: asset?.operating_system ?? "",
    location: asset?.location ?? "",
    responsible: asset?.responsible ?? "",
    status: (asset?.status ?? "active") as AssetStatus,
    acquisition_date: asset?.acquisition_date ?? "",
    warranty_until: asset?.warranty_until ?? "",
    notes: asset?.notes ?? "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));

  const mutation = useMutation({
    mutationFn: (payload: AssetInput) => (editing ? updateAsset(asset.id, payload) : createAsset(payload)),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["assets"] }),
        qc.invalidateQueries({ queryKey: ["asset-types"] }),
        qc.invalidateQueries({ queryKey: ["dashboard-summary"] }),
        ...(editing ? [qc.invalidateQueries({ queryKey: ["asset", asset.id] }), qc.invalidateQueries({ queryKey: ["asset-history", asset.id] })] : []),
      ]);
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    // Validación de ayuda al usuario; el formato de IP, la unicidad y demás reglas las valida el backend.
    const next: Record<string, string> = {};
    if (f.name.trim().length < 2) next.name = "Ingresa el nombre del equipo";
    if (f.inventory_code.trim() === "") next.inventory_code = "Ingresa el código de inventario";
    if (f.asset_type.trim() === "") next.asset_type = "Indica el tipo de equipo";
    if (f.acquisition_date && f.warranty_until && f.warranty_until < f.acquisition_date) {
      next.warranty_until = "La garantía no puede terminar antes de la adquisición";
    }
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    mutation.mutate({
      name: f.name.trim(),
      inventory_code: f.inventory_code.trim(),
      asset_type: f.asset_type.trim(),
      manufacturer: nullIfEmpty(f.manufacturer),
      model: nullIfEmpty(f.model),
      serial_number: nullIfEmpty(f.serial_number),
      ip_address: nullIfEmpty(f.ip_address),
      operating_system: nullIfEmpty(f.operating_system),
      location: nullIfEmpty(f.location),
      responsible: nullIfEmpty(f.responsible),
      status: f.status,
      acquisition_date: f.acquisition_date || null,
      warranty_until: f.warranty_until || null,
      notes: nullIfEmpty(f.notes),
    });
  }

  const input = "w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-2";

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4 sm:items-center">
      <form role="dialog" aria-modal="true" aria-labelledby="asset-form-title" onSubmit={onSubmit} noValidate
        className="my-8 w-full max-w-2xl space-y-4 rounded-lg bg-white dark:bg-slate-900 p-6 shadow-lg">
        <h3 id="asset-form-title" className="text-lg font-semibold">{editing ? "Editar activo" : "Nuevo activo"}</h3>
        {mutation.error && <p role="alert" className="rounded bg-red-50 dark:bg-red-950/40 p-3 text-sm text-red-700 dark:text-red-300">{mutation.error.message}</p>}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="a-name" className="mb-1 block text-sm font-medium">Nombre</label>
            <input id="a-name" maxLength={150} value={f.name} onChange={set("name")} className={input} />
            <FieldError message={errors.name} />
          </div>
          <div>
            <label htmlFor="a-code" className="mb-1 block text-sm font-medium">Código de inventario</label>
            <input id="a-code" maxLength={60} value={f.inventory_code} onChange={set("inventory_code")} className={input} />
            <FieldError message={errors.inventory_code} />
          </div>
          <div>
            <label htmlFor="a-type" className="mb-1 block text-sm font-medium">Tipo de equipo</label>
            <input id="a-type" list="asset-type-options" maxLength={60} value={f.asset_type} onChange={set("asset_type")} className={input} />
            <datalist id="asset-type-options">{types.map((t) => <option key={t} value={t} />)}</datalist>
            <FieldError message={errors.asset_type} />
          </div>
          <div>
            <label htmlFor="a-status" className="mb-1 block text-sm font-medium">Estado</label>
            <select id="a-status" value={f.status} onChange={set("status")} className={input}>
              {(Object.keys(STATUS_LABELS) as AssetStatus[]).map((s) => <option key={s} value={s}>{STATUS_LABELS[s]}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="a-manufacturer" className="mb-1 block text-sm font-medium">Fabricante</label>
            <input id="a-manufacturer" maxLength={100} value={f.manufacturer} onChange={set("manufacturer")} className={input} />
          </div>
          <div>
            <label htmlFor="a-model" className="mb-1 block text-sm font-medium">Modelo</label>
            <input id="a-model" maxLength={100} value={f.model} onChange={set("model")} className={input} />
          </div>
          <div>
            <label htmlFor="a-serial" className="mb-1 block text-sm font-medium">N.º de serie</label>
            <input id="a-serial" maxLength={100} value={f.serial_number} onChange={set("serial_number")} className={input} />
          </div>
          <div>
            <label htmlFor="a-ip" className="mb-1 block text-sm font-medium">Dirección IP</label>
            <input id="a-ip" maxLength={45} value={f.ip_address} onChange={set("ip_address")} className={input} />
          </div>
          <div>
            <label htmlFor="a-os" className="mb-1 block text-sm font-medium">Sistema operativo</label>
            <input id="a-os" maxLength={100} value={f.operating_system} onChange={set("operating_system")} className={input} />
          </div>
          <div>
            <label htmlFor="a-location" className="mb-1 block text-sm font-medium">Ubicación</label>
            <input id="a-location" maxLength={150} value={f.location} onChange={set("location")} className={input} />
          </div>
          <div>
            <label htmlFor="a-responsible" className="mb-1 block text-sm font-medium">Responsable</label>
            <input id="a-responsible" maxLength={150} value={f.responsible} onChange={set("responsible")} className={input} />
          </div>
          <div />
          <div>
            <label htmlFor="a-acq" className="mb-1 block text-sm font-medium">Fecha de adquisición</label>
            <input id="a-acq" type="date" value={f.acquisition_date} onChange={set("acquisition_date")} className={input} />
          </div>
          <div>
            <label htmlFor="a-warranty" className="mb-1 block text-sm font-medium">Garantía hasta</label>
            <input id="a-warranty" type="date" value={f.warranty_until} onChange={set("warranty_until")} className={input} />
            <FieldError message={errors.warranty_until} />
          </div>
        </div>
        <div>
          <label htmlFor="a-notes" className="mb-1 block text-sm font-medium">Observaciones</label>
          <textarea id="a-notes" rows={3} maxLength={5000} value={f.notes} onChange={set("notes")} className={input} />
        </div>

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm">Cancelar</button>
          <button type="submit" disabled={mutation.isPending} className="rounded bg-slate-900 dark:bg-cobalt-500 px-3 py-1.5 text-sm text-white disabled:opacity-60">
            {mutation.isPending ? "Guardando…" : "Guardar"}
          </button>
        </div>
      </form>
    </div>
  );
}
