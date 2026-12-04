import { motion } from "motion/react";
import { Copy } from "lucide-react";
import { useEffect } from "react";
import type { CapacityMonth, Schedule, ScheduleRequest } from "@/api/types";
import { PrintArea } from "@/components/PrintArea";
import { ShareActions } from "@/components/ShareActions";
import { useToast } from "@/components/toast/useToast";
import { Notice } from "@/components/ui/Notice";
import { Step } from "@/components/ui/Step";
import { cx } from "@/lib/cx";
import { formatMonth, formatSoles } from "@/lib/format";
import { EASE_OUT } from "@/lib/motion";
import { committeeKey, committeeTexts, startCommitteeReport } from "./aiTexts";
import { PHASE, SCHEDULE_LABEL } from "./labels";
import { useLiveText } from "./liveText";
import { WritingIndicator } from "./WritingIndicator";

type CommitteeNoteProps = {
  request: ScheduleRequest;
  chosenSchedule: Schedule["kind"];
};

// El sustento se pide una sola vez por solicitud y cronograma, y llega a trozos (aiTexts.ts):
// primero las cifras y después el texto. El del cronograma que se muestra primero ya viene
// precargado desde que se calculó.
const PRINT_ID = "print-committee";

export function CommitteeNote({ request, chosenSchedule }: CommitteeNoteProps) {
  const { notify } = useToast();
  const key = committeeKey(request, chosenSchedule);
  useEffect(() => {
    startCommitteeReport(request, chosenSchedule);
  }, [request, chosenSchedule]);
  const live = useLiveText(committeeTexts, key);
  const facts = live?.facts ?? null;
  const text = live?.text ?? "";
  const writing = !live || live.writing;
  const paragraphs = text.split(/\n\s*\n/).filter((p) => p.trim());

  const copy = async () => {
    if (!facts || writing) return;
    const sources = facts.sources.map((source) => `- ${source}`).join("\n");
    await navigator.clipboard.writeText(`${text}\n\nFuentes:\n${sources}`);
    notify({ title: "Sustento copiado", tone: "info" });
  };

  return (
    <PrintArea id={PRINT_ID} title="Sustento para el comité de créditos">
      <Step
        title="Sustento para el comité"
        detail={`Por qué se propone el cronograma ${SCHEDULE_LABEL[chosenSchedule].toLowerCase()} y no una cuota igual cada mes.`}
      >
        {live?.error && (
          <Notice
            tone="error"
            action={
              <button
                type="button"
                onClick={() => startCommitteeReport(request, chosenSchedule)}
                className="font-semibold underline"
              >
                Reintentar
              </button>
            }
          >
            {live.error}
          </Notice>
        )}
        {writing && paragraphs.length === 0 && <WritingIndicator label="Preparando el sustento…" />}
        {!live?.error && (paragraphs.length > 0 || facts) && (
          <>
            <ol aria-busy={writing} className="space-y-3">
              {paragraphs.map((paragraph, i) => (
                <li key={i} className="flex gap-3 text-[14.5px] leading-relaxed">
                  <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-brand-soft text-[12px] font-bold text-brand-ink">
                    {i + 1}
                  </span>
                  <span>{paragraph}</span>
                </li>
              ))}
            </ol>
            {writing && paragraphs.length > 0 && (
              <div className="no-print mt-3">
                <WritingIndicator />
              </div>
            )}
            {facts?.zone_main_activity && (
              <p className="mt-4 rounded-full bg-sunken px-5 py-3 text-[13.5px] text-muted">
                Actividad principal de la zona: {facts.zone_main_activity}
              </p>
            )}
            {facts && <CapacityChart capacity={facts.capacity} />}
          </>
        )}
        {!writing && !live?.error && (
          <>
            <div className="no-print mt-6 flex flex-wrap items-center gap-3">
              <ShareActions
                title="Sustento para el comité"
                printTarget={PRINT_ID}
                actions={["print"]}
              />
              <button
                type="button"
                onClick={copy}
                className="pressable inline-flex h-14 items-center gap-2 rounded-full bg-sunken px-7 text-[15px] font-semibold hover:bg-[#efe9e8]"
              >
                <Copy size={17} /> Copiar sustento
              </button>
            </div>
            {facts && facts.sources.length > 0 && (
              <div className="mt-6 border-t border-sep pt-4">
                <p className="text-[12px] font-semibold text-muted">Fuentes</p>
                <ul className="mt-1.5 space-y-1 text-[12px] leading-snug text-muted">
                  {facts.sources.map((source) => (
                    <li key={source}>{source}</li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </Step>
    </PrintArea>
  );
}

function CapacityChart({ capacity }: { capacity: CapacityMonth[] }) {
  const max = Math.max(...capacity.map((c) => Math.max(c.max_installment, c.installment)), 1);
  return (
    <div className="print-keep mt-6 rounded-[28px] bg-sunken p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[13.5px] font-semibold">Cuota propuesta frente a lo que puede pagar</p>
        <p className="text-[12px] text-muted">Cada mes, según su ciclo</p>
      </div>
      <div className="mt-4 flex h-[150px] items-end gap-1.5">
        {capacity.map((month, index) => {
          const over = month.installment > month.max_installment + 0.5;
          return (
            <div
              key={month.month}
              className="relative flex h-full flex-1 items-end"
              title={`${formatMonth(month.month)} · ${PHASE[month.phase].label} · cuota ${formatSoles(month.installment)} · puede ${formatSoles(month.max_installment)}`}
            >
              <motion.div
                className="absolute inset-x-0 bottom-0 origin-bottom rounded-t-[6px] bg-white"
                style={{ height: `${(month.max_installment / max) * 100}%` }}
                initial={{ scaleY: 0 }}
                animate={{ scaleY: 1 }}
                transition={{ duration: 0.5, ease: EASE_OUT, delay: index * 0.02 }}
              />
              <motion.div
                className={cx(
                  "relative mx-auto w-1/2 origin-bottom rounded-t-[4px]",
                  over ? "bg-bad" : "bg-brand",
                )}
                style={{ height: `${Math.max(2, (month.installment / max) * 100)}%` }}
                initial={{ scaleY: 0 }}
                animate={{ scaleY: 1 }}
                transition={{ duration: 0.5, ease: EASE_OUT, delay: 0.1 + index * 0.02 }}
              />
            </div>
          );
        })}
      </div>
      <div className="mt-1.5 flex gap-1.5 text-[11px] font-medium text-muted">
        {capacity.map((month) => (
          <span key={month.month} className="flex-1 text-center">
            {formatMonth(month.month).slice(0, 3)}
          </span>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-white ring-1 ring-sep-strong" />
          Cuota máxima del mes
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-brand" />
          Cuota propuesta
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-bad" />
          Supera lo que puede pagar
        </span>
      </div>
    </div>
  );
}
