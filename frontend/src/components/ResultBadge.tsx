import type { RunStatus } from "../services/automations";

const STYLES: Record<RunStatus, string> = {
  OK: "bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-300",
  WARNING: "bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-300",
  ERROR: "bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-300",
};

// El resultado se comunica con texto, no solo con color.
export default function ResultBadge({ status }: { status: RunStatus }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[status]}`}>{status}</span>;
}
