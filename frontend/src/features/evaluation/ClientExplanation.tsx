import { MessageSquareText } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { ExplanationRequest, Schedule, ScheduleRequest } from "@/api/types";
import { PrintArea } from "@/components/PrintArea";
import { ShareActions } from "@/components/ShareActions";
import { Notice } from "@/components/ui/Notice";
import { StatusPill } from "@/components/ui/StatusPill";
import { Step } from "@/components/ui/Step";
import { explanationBody, explanationKey, explanationTexts, startExplanation } from "./aiTexts";
import { SCHEDULE_LABEL } from "./labels";
import { useLiveText } from "./liveText";
import { WritingIndicator } from "./WritingIndicator";

type ClientExplanationProps = {
  request: ScheduleRequest;
  schedule: Schedule;
};

// La explicación se pide una sola vez por solicitud y cronograma, y llega a trozos (aiTexts.ts).
// La del cronograma que se muestra primero ya viene precargada al abrirla.
const PRINT_ID = "print-client-explanation";

/**
 * Explicación en lenguaje simple del cronograma elegido, para el cliente. Se muestra con un botón
 * (no al cargar) y se puede imprimir o enviar por WhatsApp tal cual.
 */
export function ClientExplanation({ request, schedule }: ClientExplanationProps) {
  const body = useMemo(() => explanationBody(request, schedule), [request, schedule]);
  const key = explanationKey(body);
  const [askedKey, setAskedKey] = useState<string | null>(null);
  // Ya se abrió en esta pantalla, o antes (al volver a un cronograma o a la evaluación).
  const asked = askedKey === key || explanationTexts.isOpened(key);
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
  const key = explanationKey(body);
  // Si ya venía precargada, solo se muestra; si no, se pide aquí.
  useEffect(() => {
    startExplanation(body);
    explanationTexts.markOpened(key);
  }, [body, key]);
  const live = useLiveText(explanationTexts, key);

  if (live?.error)
    return (
      <Notice
        tone="error"
        action={
          <button
            type="button"
            onClick={() => startExplanation(body)}
            className="font-semibold underline"
          >
            Reintentar
          </button>
        }
      >
        {live.error}
      </Notice>
    );
  if (!live || (live.writing && !live.text.trim()))
    return <WritingIndicator label="Preparando la explicación…" />;

  const paragraphs = live.text.split(/\n\s*\n/).filter((p) => p.trim());
  return (
    <>
      <div
        aria-busy={live.writing}
        className="print-keep rounded-[24px] bg-sunken px-6 py-5 max-sm:px-5"
      >
        <div className="space-y-3 text-[15.5px] leading-relaxed">
          {paragraphs.map((paragraph, i) => (
            <p key={i} className="whitespace-pre-line">
              {paragraph}
            </p>
          ))}
        </div>
      </div>
      {live.writing ? (
        <div className="no-print mt-3">
          <WritingIndicator />
        </div>
      ) : (
        <>
          <div className="no-print mt-3 flex flex-wrap items-center gap-2 text-[12.5px] text-muted">
            <StatusPill tone={live.origin === "llm" ? "brand" : "neutral"}>
              {live.origin === "llm" ? "Redactada con IA" : "Texto de plantilla"}
            </StatusPill>
            <span>
              Revísala antes de enviarla: las cuotas finales se confirman al aprobar el crédito.
            </span>
          </div>
          <ShareActions className="mt-5" title={title} text={live.text} printTarget={PRINT_ID} />
        </>
      )}
    </>
  );
}
