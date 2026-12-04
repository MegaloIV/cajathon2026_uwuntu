const dateTimeFormat = new Intl.DateTimeFormat("es-PE", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "America/Lima",
});

/** Fecha y hora de Lima de una evaluación guardada (p. ej. "4 dic. 2026, 10:32"). */
export const formatDateTime = (iso: string) => dateTimeFormat.format(new Date(iso));
