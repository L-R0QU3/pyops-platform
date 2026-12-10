import type { ReactNode } from "react";

interface Props {
  title: string;
  children: ReactNode;
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmDialog({ title, children, confirmLabel, busy, onConfirm, onCancel }: Props) {
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4 sm:items-center">
      <div role="dialog" aria-modal="true" aria-labelledby="confirm-title" className="w-full max-w-md rounded-lg bg-white dark:bg-slate-900 p-6 shadow-lg">
        <h3 id="confirm-title" className="mb-2 text-lg font-semibold">{title}</h3>
        <div className="mb-4 text-sm text-slate-600 dark:text-slate-400">{children}</div>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onCancel} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm">Cancelar</button>
          <button type="button" disabled={busy} onClick={onConfirm} className="rounded bg-red-600 px-3 py-1.5 text-sm text-white disabled:opacity-60">
            {busy ? "Procesando…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
