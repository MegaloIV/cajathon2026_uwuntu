import { ArrowRight, ArrowUpRight, ChevronRight } from "lucide-react";
import type { EvaluationSummary } from "@/api/types";
import { Card } from "@/components/ui/Card";

import { PLAN_B_STATUS } from "@/features/evaluation/labels";
import { formatPercent, formatSoles } from "@/lib/format";
import { evaluationLight, LIGHT } from "./advisorStats";
import { RowPill } from "./RowPill";

type RecentEvaluationsProps = {
  evaluations: EvaluationSummary[];
  loading: boolean;
  onOpen: (id: string) => void;
  onSeeAll: () => void;
  onEvaluate: () => void;
};

const SHOWN = 5;

const shortDate = new Intl.DateTimeFormat("es-PE", {
  day: "numeric",
  month: "short",
  timeZone: "America/Lima",
});

/** Las últimas evaluaciones del asesor, con su probabilidad de atraso y el estado del plan B. */
export function RecentEvaluations({
  evaluations,
  loading,
  onOpen,
  onSeeAll,
  onEvaluate,
}: RecentEvaluationsProps) {
  const latest = evaluations.slice(0, SHOWN);
  return (
    <Card className="h-full p-5 sm:p-7">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-[20px] font-bold tracking-[-0.015em]">
            Tus últimas evaluaciones
          </h2>
          <p className="mt-0.5 text-[13.5px] text-muted">
            Probabilidad de atraso del cronograma recomendado y en qué va el plan B.
          </p>
        </div>
        {latest.length > 0 && (
          <button
            type="button"
            onClick={onSeeAll}
            className="pressable inline-flex shrink-0 items-center gap-1 rounded-full bg-sunken px-3.5 py-2 text-[12.5px] font-semibold text-ink hover:bg-[#efeceb]"
          >
            Ver todas
            <ArrowUpRight size={14} />
          </button>
        )}
      </div>

      {loading ? (
        <ul className="mt-5 space-y-2" aria-hidden>
          {Array.from({ length: 4 }, (_, i) => (
            <li key={i} className="rounded-[20px] bg-sunken px-4 py-3.5">
              <span className="block h-4 w-44 animate-pulse rounded-full bg-white/70" />
              <span className="mt-2 block h-3 w-28 animate-pulse rounded-full bg-white/70" />
            </li>
          ))}
        </ul>
      ) : latest.length === 0 ? (
        <div className="mt-5 flex flex-col items-center gap-4 rounded-[24px] bg-sunken px-5 py-8 text-center">
          <p className="text-[14px] font-medium text-muted">
            Aún no tienes evaluaciones: empieza con Evaluar.
          </p>
          <button
            type="button"
            onClick={onEvaluate}
            className="pressable inline-flex h-11 items-center gap-2 rounded-full bg-brand px-5 text-[14px] font-semibold text-white hover:bg-brand-hover"
          >
            Evaluar a un cliente
            <ArrowRight size={16} />
          </button>
        </div>
      ) : (
        <ul className="mt-5 space-y-2">
          {latest.map((e) => {
            const level = evaluationLight(e);
            const light = level === null ? null : LIGHT[level];
            const showPlanB = e.has_plan_b_offer || e.plan_b_status !== "not_offered";
            const planB = PLAN_B_STATUS[e.plan_b_status];
            return (
              <li key={e.id}>
                <button
                  type="button"
                  onClick={() => onOpen(e.id)}
                  className="pressable flex w-full items-center gap-3 rounded-[20px] bg-sunken px-4 py-3 text-left hover:bg-sunken/70"
                >
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[14.5px] font-semibold">
                      {e.business_type_name} · {e.zone_name}
                    </span>
                    <span className="tnum mt-0.5 block text-[12.5px] text-muted">
                      {shortDate.format(new Date(e.created_at))}
                      {e.amount !== null && ` · ${formatSoles(e.amount)}`}
                      {e.term_months !== null && ` · ${e.term_months} meses`}
                    </span>
                    {showPlanB && (
                      <span className="mt-1.5 block">
                        <RowPill tone={planB.tone}>Plan B: {planB.label}</RowPill>
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 text-right">
                    {light && e.p_late_weighted !== null ? (
                      <RowPill tone={light.tone}>
                        {formatPercent(e.p_late_weighted)} · {light.label}
                      </RowPill>
                    ) : (
                      <span className="text-[13px] text-muted">—</span>
                    )}
                    <span className="mt-1 block text-[11.5px] text-muted">de atraso</span>
                  </span>
                  <ChevronRight size={18} className="shrink-0 text-muted" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
