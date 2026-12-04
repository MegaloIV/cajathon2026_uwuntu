/** Aviso sutil de que el texto todavía se está escribiendo (llega a trozos desde la IA). */
export function WritingIndicator({ label = "Escribiendo…" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-[12.5px] text-muted">
      <span className="flex gap-1" aria-hidden>
        {[0, 1, 2].map((dot) => (
          <span
            key={dot}
            className="h-1.5 w-1.5 rounded-full bg-brand motion-safe:animate-pulse"
            style={{ animationDelay: `${dot * 180}ms` }}
          />
        ))}
      </span>
      {label}
    </span>
  );
}
