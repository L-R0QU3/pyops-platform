interface Props {
  page: number;
  pages: number;
  total: number;
  pageSize: number;
  onPage: (page: number) => void;
}

export default function Pagination({ page, pages, total, pageSize, onPage }: Props) {
  const first = total > 0 ? (page - 1) * pageSize + 1 : 0;
  const last = Math.min(page * pageSize, total);
  return (
    <div className="flex items-center justify-between text-sm text-slate-600 dark:text-slate-400">
      <span>Mostrando {first}–{last} de {total}</span>
      <div className="flex items-center gap-2">
        <button type="button" onClick={() => onPage(page - 1)} disabled={page <= 1} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 disabled:opacity-40">Anterior</button>
        <span>Página {page} de {pages}</span>
        <button type="button" onClick={() => onPage(page + 1)} disabled={page >= pages} className="rounded border border-slate-300 dark:border-slate-700 px-3 py-1 disabled:opacity-40">Siguiente</button>
      </div>
    </div>
  );
}
