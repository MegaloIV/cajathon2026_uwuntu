import { ChevronRight } from "lucide-react";
import type { EvaluationSummary } from "@/api/types";
import { StatusPill } from "@/components/ui/StatusPill";
import { PLAN_B_STATUS, SCHEDULE_LABEL } from "@/features/evaluation/labels";
import { advisorLabel } from "@/lib/advisor";
import { formatPercent, formatSoles } from "@/lib/format";
import { formatDateTime } from "./format";

type EvaluationRowProps = {
  evaluation: EvaluationSummary;
  showAdvisor: boolean;
  onOpen: (id: string) => void;
};

export function EvaluationRow({ evaluation: e, showAdvisor, onOpen }: EvaluationRowProps) {
  const planB = PLAN_B_STATUS[e.plan_b_status];
  const showPlanB = e.has_plan_b_offer || e.plan_b_status !== "not_offered";
  const advisor = showAdvisor ? advisorLabel(e.advisor_name, e.advisor_id) : null;
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(e.id)}
        className="pressable flex w-full items-center gap-4 rounded-[24px] bg-sunken px-5 py-4 text-left hover:bg-sunken/70"
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[15px] font-semibold">
            {e.business_type_name} · {e.zone_name}
          </span>
          <span className="mt-0.5 block text-[12.5px] text-muted">
            {formatDateTime(e.created_at)}
            {advisor && ` · ${advisor}`}
            {showAdvisor && ` · ${e.region}`}
          </span>
        </span>
        <span className="tnum hidden text-right sm:block">
          <span className="block text-[14px] font-semibold">
            {e.amount === null ? "—" : formatSoles(e.amount)}
          </span>
          <span className="block text-[12.5px] text-muted">
            {e.term_months === null ? "—" : `${e.term_months} meses`}
          </span>
        </span>
        <span className="tnum w-[130px] text-right max-md:hidden">
          <span className="block text-[14px] font-semibold">
            {e.p_late_weighted === null ? "—" : formatPercent(e.p_late_weighted)}
          </span>
          <span className="block text-[12px] text-muted">
            atraso · {SCHEDULE_LABEL[e.recommended_kind]}
          </span>
        </span>
        <span className="hidden w-[170px] justify-end lg:flex">
          {showPlanB && <StatusPill tone={planB.tone}>Plan B: {planB.label}</StatusPill>}
        </span>
        <ChevronRight size={18} className="shrink-0 text-muted" />
      </button>
    </li>
  );
}
