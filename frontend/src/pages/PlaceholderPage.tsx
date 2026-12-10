export default function PlaceholderPage({ title, phase }: { title: string; phase: number }) {
  return (
    <section>
      <h2 className="mb-2 text-2xl font-semibold">{title}</h2>
      <p className="text-slate-500">Módulo pendiente: se implementa en la FASE {phase}.</p>
    </section>
  );
}
