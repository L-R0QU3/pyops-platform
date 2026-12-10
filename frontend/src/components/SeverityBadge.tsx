import type { Severity } from "../services/incidents";

const STYLES: Record<Severity, string> = {
  INFO: "bg-blue-100 dark:bg-blue-900/50 text-blue-800 dark:text-blue-300",
  WARNING: "bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-300",
  CRITICAL: "bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-300",
};

// La severidad se comunica con texto, no solo con color.
export default function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[severity]}`}>{severity}</span>;
}
