import { MessageSquareText } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { api } from "@/api/endpoints";
import type {
  ExplanationRequest,
  ExplanationResponse,
  Schedule,
  ScheduleRequest,
} from "@/api/types";
import { PrintArea } from "@/components/PrintArea";
import { ShareActions } from "@/components/ShareActions";
import { Notice } from "@/components/ui/Notice";
import { StatusPill } from "@/components/ui/StatusPill";
import { Step } from "@/components/ui/Step";
import { useApiResource } from "@/hooks/useApiResource";
import { SCHEDULE_LABEL } from "./labels";

type ClientExplanationProps = {
  request: ScheduleRequest;
  schedule: Schedule;
};

// La explicación la redacta el LLM y tarda segundos: se pide una sola vez por solicitud y
// cronograma (la llave es el mismo cuerpo que se envía). Volver a un cronograma ya explicado la
// muestra sin repetir la llamada.
const MAX_REMEMBERED = 8;
const PRINT_ID = "print-client-explanation";
const explanations = new Map<string, Promise<ExplanationResponse>>();

const keyOf = (body: ExplanationRequest) => JSON.stringify(body);

function rememberedExplanation(body: ExplanationRequest) {
  const key = keyOf(body);
  const known = explanations.get(key);
  if (known) return known;
  const pending = api.scheduleExplanation(body);
  explanations.set(key, pending);
  if (explanations.size > MAX_REMEMBERED) explanations.delete(explanations.keys().next().value!);
  // Si falla no se recuerda: "Reintentar" tiene que volver a pedirla.
  pending.catch(() => explanations.delete(key));
  return pending;
}

/**
 * Explicación en lenguaje simple del cronograma elegido, para el cliente. Se pide con un botón
 * (no al cargar) y se puede imprimir o enviar por WhatsApp tal cual.
 */
export function ClientExplanation({ request, schedule }: ClientExplanationProps) {
  const body = useMemo<ExplanationRequest>(
    () => ({ business_type: request.business_type, zone: request.zone, schedule }),
    [request.business_type, request.zone, schedule],
  );
  const key = keyOf(body);
  const [askedKey, setAskedKey] = useState<string | null>(null);
  // Ya se pidió en esta pantalla, o antes (al volver a un cronograma o a la evaluación).
  const asked = askedKey === key || explanations.has(key);
  // "Estacional + plan B" → "estacional + plan B": solo la inicial en minúscula.
  const name = SCHEDULE_LABEL[schedule.kind];
  const label = name.charAt(0).toLowerCase() + name.slice(1);

  return (
    <PrintArea id={PRINT_ID} title={`Tu cronograma ${label}, explicado`}>
      <Step
        title="Explicación para el cliente"
        detail={`Un texto sencillo del cronograma ${label}: cuánto paga, cuándo y por qué.`}
      >
        {asked ? (
          <ExplanationText key={key} body={body} title={`Tu cronograma ${label}`} />
        ) : (
          <button
            type="button"
            onClick={() => setAskedKey(key)}
            className="pressable no-print inline-flex h-14 items-center gap-2 rounded-full bg-brand px-6 text-[15px] font-semibold text-white hover:bg-brand-hover"
          >
            <MessageSquareText size={17} /> Explicar al cliente
          </button>
        )}
      </Step>
    </PrintArea>
  );
}

function ExplanationText({ body, title }: { body: ExplanationRequest; title: string }) {
  const load = useCallback(() => rememberedExplanation(body), [body]);
  const { data, error, loading, reload } = useApiResource(load);

  if (loading)
    return (
      <p role="status" className="text-[13.5px] text-muted">
        Preparando la explicación…
      </p>
    );
  if (error || !data)
    return (
      <Notice
        tone="error"
        action={
          <button type="button" onClick={reload} className="font-semibold underline">
            Reintentar
          </button>
        }
      >
        {error ?? "No se pudo preparar la explicación."}
      </Notice>
    );

  const paragraphs = data.text.split(/\n\s*\n/).filter((p) => p.trim());
  return (
    <>
      <div className="print-keep rounded-[24px] bg-sunken px-6 py-5 max-sm:px-5">
        <div className="space-y-3 text-[15.5px] leading-relaxed">
          {paragraphs.map((paragraph, i) => (
            <p key={i} className="whitespace-pre-line">
              {paragraph}
            </p>
          ))}
        </div>
      </div>
      <div className="no-print mt-3 flex flex-wrap items-center gap-2 text-[12.5px] text-muted">
        <StatusPill tone={data.origin === "llm" ? "brand" : "neutral"}>
          {data.origin === "llm" ? "Redactada con IA" : "Texto de plantilla"}
        </StatusPill>
        <span>
          Revísala antes de enviarla: las cuotas finales se confirman al aprobar el crédito.
        </span>
      </div>
      <ShareActions className="mt-5" title={title} text={data.text} printTarget={PRINT_ID} />
    </>
  );
}
