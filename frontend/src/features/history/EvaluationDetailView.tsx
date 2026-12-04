import { ArrowLeft } from "lucide-react";
import { useCallback, useState } from "react";
import { api } from "@/api/endpoints";
import type { Schedule } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { Reveal } from "@/components/ui/Reveal";
import { Stat } from "@/components/ui/Stat";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { AdvisorSummaryCard, type ResultsView } from "@/features/evaluation/AdvisorSummaryCard";
import { ClientExplanation } from "@/features/evaluation/ClientExplanation";
import { CommitteeNote } from "@/features/evaluation/CommitteeNote";
import { CycleSection } from "@/features/evaluation/CycleSection";
import { EarlyWarningCard } from "@/features/evaluation/EarlyWarningCard";
import { PlanBSection } from "@/features/evaluation/PlanBSection";
import { RiskCard } from "@/features/evaluation/RiskCard";
import { SchedulesSection } from "@/features/evaluation/SchedulesSection";
import { useApiResource } from "@/hooks/useApiResource";
import { advisorLabel } from "@/lib/advisor";
import { formatMonthLong, formatPercent, formatSoles } from "@/lib/format";
import { formatDateTime } from "./format";
import { RequestContext } from "./RequestContext";

type EvaluationDetailViewProps = { evaluationId: string; onBack: () => void };

export function EvaluationDetailView({ evaluationId, onBack }: EvaluationDetailViewProps) {
  const load = useCallback(() => api.evaluation(evaluationId), [evaluationId]);
  const { data, error, loading, reload } = useApiResource(load);
  const [chosenKind, setChosenKind] = useState<Schedule["kind"] | null>(null);
  // Al volver a una evaluación se ve el detalle completo; el resumen permite la vista simple.
  const { user } = useAuth();
  // Igual que al evaluar: el asesor ve primero la vista simple y el gerente la completa.
  const [view, setView] = useState<ResultsView>(() => (isManager(user?.role) ? "full" : "simple"));

  const summary = data?.summary;
  // El gerente ve quién la hizo; el asesor solo ve las suyas.
  const advisor =
    summary && isManager(user?.role)
      ? advisorLabel(summary.advisor_name, summary.advisor_id)
      : null;
  const request = data?.request ?? null;
  const response = data?.response ?? null;
  const kind = chosenKind ?? summary?.recommended_kind ?? "seasonal";
  const planB = response?.schedules.find((s) => s.kind === "seasonal_plan_b");
  const chosenSchedule =
    response?.schedules.find((s) => s.kind === kind) ?? response?.schedules[0] ?? null;
  const showDetail = view === "full" || !response?.summary;

  return (
    <div className="space-y-5">
      <button
        type="button"
        onClick={onBack}
        className="pressable inline-flex items-center gap-2 rounded-full bg-white px-4 py-2.5 text-[14px] font-semibold shadow-[0_1px_2px_rgba(60,20,10,0.05)] hover:bg-white/80"
      >
        <ArrowLeft size={16} /> Volver a la lista
      </button>

      {error && (
        <Notice
          tone="error"
          action={
            <button type="button" onClick={reload} className="font-semibold underline">
              Reintentar
            </button>
          }
        >
          {error}
        </Notice>
      )}

      {loading && !data && (
        <Card>
          <p className="py-6 text-center text-[14px] text-muted">Cargando evaluación…</p>
        </Card>
      )}

      {summary && (
        <Reveal index={0}>
          <Card className="p-5 sm:p-7">
            <p className="text-[13px] font-medium text-muted">
              {formatDateTime(summary.created_at)} · {summary.region}
              {advisor &&
                ` · ${advisor}${summary.advisor_agency ? ` (${summary.advisor_agency})` : ""}`}
              {summary.demo_data && " · con datos de demostración"}
            </p>
            <h2 className="mt-1 font-display text-[22px] font-bold tracking-[-0.015em] sm:text-[24px]">
              {summary.business_type_name} en {summary.zone_name}
            </h2>
            <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat
                label="Monto"
                value={summary.amount === null ? "—" : formatSoles(summary.amount)}
              />
              <Stat
                label="Plazo"
                value={summary.term_months === null ? "—" : `${summary.term_months} meses`}
              />
              <Stat
                label="TEA"
                value={request ? formatPercent(request.annual_rate, 1) : "—"}
                detail={
                  request ? `Primera cuota: ${formatMonthLong(request.start_month)}` : undefined
                }
              />
              <Stat
                label="Probabilidad de atraso"
                value={
                  summary.p_late_weighted === null ? "—" : formatPercent(summary.p_late_weighted)
                }
                detail="Del cronograma recomendado"
              />
            </div>
          </Card>
        </Reveal>
      )}

      {data && data.notices.length > 0 && (
        <div className="space-y-2">
          {data.notices.map((notice) => (
            <Notice key={notice}>{notice}</Notice>
          ))}
        </div>
      )}

      {response && (
        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_440px]">
          <div className="min-w-0 space-y-5">
            {response.summary && (
              <Reveal index={1}>
                <AdvisorSummaryCard summary={response.summary} view={view} onViewChange={setView} />
              </Reveal>
            )}
            {showDetail && response.cycle && (
              <Reveal index={1}>
                <CycleSection cycle={response.cycle} />
              </Reveal>
            )}
            {showDetail && (
              <Reveal index={2}>
                <SchedulesSection
                  schedules={response.schedules}
                  kind={kind}
                  onKindChange={setChosenKind}

                  amount={request?.amount}
                />
              </Reveal>
            )}
            {planB && (
              <Reveal index={3}>
                <PlanBSection schedule={planB} evaluationId={evaluationId} />
              </Reveal>
            )}
            {request && chosenSchedule && (
              <Reveal index={4}>
                <ClientExplanation request={request} schedule={chosenSchedule} />
              </Reveal>
            )}
            {request && (
              <Reveal index={4}>
                <CommitteeNote request={request} chosenSchedule={kind} />
              </Reveal>
            )}
          </div>
          <div className="space-y-5 xl:sticky xl:top-6">
            <Reveal index={1}>
              <RiskCard result={response} />
            </Reveal>
            {response.early_warning && (
              <Reveal index={2}>
                <EarlyWarningCard warning={response.early_warning} />
              </Reveal>
            )}
            {request && (
              <Reveal index={3}>
                <RequestContext request={request} />
              </Reveal>
            )}
            {response.notices.length > 0 && (
              <Reveal index={4} className="space-y-2">
                {response.notices.map((notice) => (
                  <Notice key={notice}>{notice}</Notice>
                ))}
              </Reveal>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
