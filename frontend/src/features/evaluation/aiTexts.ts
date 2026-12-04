import { api } from "@/api/endpoints";
import type {
  CommitteeReportFacts,
  ExplanationRequest,
  Schedule,
  ScheduleRequest,
} from "@/api/types";
import { LiveTexts, type LiveTextSource } from "./liveText";

// La explicación y el sustento los redacta el LLM y tardan segundos: se piden una sola vez por
// solicitud y cronograma (la llave es el mismo cuerpo que se envía) y llegan a trozos. Volver a un
// cronograma ya visto, o el doble montaje de React en desarrollo, no repite la llamada.
const MAX_REMEMBERED = 8;

export const committeeTexts = new LiveTexts<CommitteeReportFacts>(MAX_REMEMBERED);
export const explanationTexts = new LiveTexts<never>(MAX_REMEMBERED);

export const committeeKey = (request: ScheduleRequest, kind: Schedule["kind"]) =>
  JSON.stringify([request, kind]);

export const explanationKey = (body: ExplanationRequest) => JSON.stringify(body);

export const explanationBody = (
  request: ScheduleRequest,
  schedule: Schedule,
): ExplanationRequest => ({
  business_type: request.business_type,
  zone: request.zone,
  schedule,
});

const committeeSource = (
  request: ScheduleRequest,
  kind: Schedule["kind"],
): LiveTextSource<CommitteeReportFacts> => ({
  stream: (onEvent, signal) => api.streamCommitteeReport(request, kind, onEvent, signal),
  fallback: async () => {
    const { text, origin, ...facts } = await api.committeeReport(request, kind);
    return { text, origin, facts };
  },
});

const explanationSource = (body: ExplanationRequest): LiveTextSource<never> => ({
  stream: (onEvent, signal) => api.streamScheduleExplanation(body, onEvent, signal),
  fallback: async () => {
    const { text, origin } = await api.scheduleExplanation(body);
    return { text, origin, facts: null };
  },
});

/** Arranca (o retoma, si falló) el sustento para el comité; devuelve su llave. */
export function startCommitteeReport(request: ScheduleRequest, kind: Schedule["kind"]) {
  const key = committeeKey(request, kind);
  committeeTexts.start(key, () => committeeSource(request, kind));
  return key;
}

/** Arranca (o retoma, si falló) la explicación para el cliente; devuelve su llave. */
export function startExplanation(body: ExplanationRequest) {
  const key = explanationKey(body);
  explanationTexts.start(key, () => explanationSource(body));
  return key;
}

/**
 * Precarga, apenas está el cronograma, el sustento y la explicación del cronograma que se muestra
 * primero: al abrirlos ya están avanzados o listos. Devuelve cómo cancelar lo que siga en camino
 * (al cambiar la solicitud o salir de la pantalla); lo ya terminado se conserva.
 */
export function preloadTexts(request: ScheduleRequest, schedule: Schedule) {
  const committee = startCommitteeReport(request, schedule.kind);
  const explanation = startExplanation(explanationBody(request, schedule));
  return () => {
    committeeTexts.cancel(committee);
    explanationTexts.cancel(explanation);
  };
}
