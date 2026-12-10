import type { MonitorStatus } from "../services/dashboard";

const STYLES: Record<MonitorStatus, string> = {
  ONLINE: "bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-300",
  OFFLINE: "bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-300",
  WARNING: "bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-300",
  UNKNOWN: "bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300",
};

// El estado se comunica con texto, no solo con color.
export default function StatusBadge({ status }: { status: MonitorStatus }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[status]}`}>{status}</span>;
}
