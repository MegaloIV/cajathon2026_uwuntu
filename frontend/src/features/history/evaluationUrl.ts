// La evaluación abierta queda en la URL (?evaluation=<id>) para no perderla al recargar.

const PARAM = "evaluation";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Id de la evaluación en la URL, o null si no hay (o no es un id válido). */
export function evaluationFromUrl(): string | null {
  const id = new URLSearchParams(window.location.search).get(PARAM);
  return id && UUID.test(id) ? id : null;
}

/** Deja el id en la URL (o lo quita con null) sin recargar ni sumar una entrada al historial. */
export function setEvaluationInUrl(id: string | null) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set(PARAM, id);
  else url.searchParams.delete(PARAM);
  if (url.href !== window.location.href) window.history.replaceState(window.history.state, "", url);
}
