import type { AdvisorSummary } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Segmented } from "@/components/ui/Segmented";
import { StatusPill, type Tone } from "@/components/ui/StatusPill";
import { cx } from "@/lib/cx";
import { formatSoles } from "@/lib/format";
import { SCHEDULE_LABEL } from "./labels";

export type ResultsView = "simple" | "full";

const LIGHTS: { id: AdvisorSummary["light"]; on: string }[] = [
  { id: "green", on: "bg-ok" },
  { id: "amber", on: "bg-warn" },
  { id: "red", on: "bg-bad" },
];

// El color nunca va solo: cada luz lleva su texto (accesibilidad, CONVENCIONES del frontend).
const DECISION: Record<AdvisorSummary["decision"], { label: string; tone: Tone }> = {
  grant: { label: "Verde · Otorgar", tone: "ok" },
  grant_with_care: { label: "Ámbar · Otorgar con cuidado", tone: "warn" },
  refer_to_committee: { label: "Rojo · No otorgar o derivar a comité", tone: "bad" },
};

type AdvisorSummaryCardProps = {
  summary: AdvisorSummary;
  view: ResultsView;
  onViewChange: (view: ResultsView) => void;
};

/** Vista simple para el asesor: semáforo, una frase y la cuota del cronograma recomendado. */
export function AdvisorSummaryCard({ summary, view, onViewChange }: AdvisorSummaryCardProps) {
  const decision = DECISION[summary.decision];
  const sameInstallment = Math.abs(summary.max_installment - summary.min_installment) < 0.5;
  return (
    <Card>
      <div className="flex flex-wrap items-start gap-5">
        <div
          role="img"
          aria-label={`Semáforo: ${decision.label}`}
          className="flex shrink-0 flex-col gap-2 rounded-full bg-ink p-2.5"
        >
          {LIGHTS.map((light) => (
            <span
              key={light.id}
              className={cx(
                "h-7 w-7 rounded-full transition-colors",
                light.id === summary.light ? light.on : "bg-white/15",
              )}
            />
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <StatusPill tone={decision.tone}>{decision.label}</StatusPill>
            <Segmented
              label="Vista de los resultados"
              value={view}
              onChange={onViewChange}
              options={[
                { value: "simple", label: "Simple" },
                { value: "full", label: "Completo" },
              ]}
              className="w-56"
            />
          </div>
          <p className="mt-3 font-display text-[19px] font-bold leading-snug tracking-[-0.01em]">
            {summary.recommendation}
          </p>
          <div className="mt-4 flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <span className="text-[13px] text-muted">
              Cuota con el cronograma {SCHEDULE_LABEL[summary.recommended_schedule].toLowerCase()}
            </span>
            <span className="tnum font-display text-[26px] font-bold tracking-[-0.02em]">
              {sameInstallment
                ? formatSoles(summary.max_installment)
                : `${formatSoles(summary.min_installment)} a ${formatSoles(summary.max_installment)}`}
            </span>
          </div>
          {summary.reasons.length > 0 && (
            <ul className="mt-3 space-y-1 text-[13px] leading-snug text-muted">
              {summary.reasons.map((reason) => (
                <li key={reason}>· {reason}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Card>
  );
}
