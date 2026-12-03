import type { Schedule } from "@/api/types";
import { InstallmentBars } from "@/components/InstallmentBars";
import { InstallmentTable } from "@/components/InstallmentTable";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Segmented } from "@/components/ui/Segmented";
import { Stat } from "@/components/ui/Stat";
import { Step } from "@/components/ui/Step";
import { formatMonth, formatPercent, formatSoles } from "@/lib/format";
import { SCENARIOS, SCHEDULE_LABEL } from "./labels";

type SchedulesSectionProps = {
  schedules: Schedule[];
  kind: Schedule["kind"];
  onKindChange: (kind: Schedule["kind"]) => void;
  number: number;
};

export function SchedulesSection({ schedules, kind, onKindChange, number }: SchedulesSectionProps) {
  const selected = schedules.find((s) => s.kind === kind) ?? schedules[0];
  const fixed = schedules.find((s) => s.kind === "fixed");
  const graceMonths = selected.grace_period?.months ?? [];
  const extraCost = fixed ? selected.client_total_cost - fixed.client_total_cost : 0;

  return (
    <Step
      number={number}
      title="Cronogramas"
      detail="Los tres que calcula el motor: la cuota fija de siempre, la estacional y la estacional con plan B."
    >
      <Segmented
        label="Cronograma"
        value={kind}
        onChange={onKindChange}
        options={schedules.map((s) => ({ value: s.kind, label: SCHEDULE_LABEL[s.kind] }))}
      />

      <InstallmentBars
        installments={selected.installments}
        graceMonths={graceMonths}
        reference={
          fixed && kind !== "fixed"
            ? { amount: fixed.installments[0]?.amount ?? 0, label: "Cuota fija" }
            : undefined
        }
      />

      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="El cliente paga en total"
          value={formatSoles(selected.client_total_cost)}
          detail={
            fixed && kind !== "fixed"
              ? `${extraCost >= 0 ? "+" : "−"}${formatSoles(Math.abs(extraCost))} frente a la cuota fija`
              : `${selected.installments.length} cuotas`
          }
        />
        <Stat
          label="Probabilidad de atraso"
          value={formatPercent(selected.p_late_weighted)}
          detail="Ponderada por los escenarios del ENFEN"
          warning={selected.p_late_weighted >= 0.4}
        />
        <Stat
          label="La Caja recupera la mitad"
          value={
            selected.recovery_time_months
              ? `Mes ${selected.recovery_time_months}`
              : "Fuera del plazo"
          }
          detail="En valor presente"
        />
        <Stat
          label="Valor presente para la Caja"
          value={formatSoles(selected.lender_pv)}
          detail={
            fixed && kind !== "fixed"
              ? selected.lender_pv >= fixed.lender_pv - 0.5
                ? "No es menor que el de la cuota fija"
                : "Menor que el de la cuota fija"
              : "Lo que vale hoy lo que se cobra"
          }
        />
      </div>

      {selected.grace_period && (
        <p className="mt-4 rounded-full bg-sunken px-5 py-3 text-[13.5px] font-medium text-muted">
          {selected.grace_period.kind === "full"
            ? "Gracia total"
            : "Gracia parcial (solo intereses)"}{" "}
          en {selected.grace_period.months.map(formatMonth).join(", ")}.
        </p>
      )}

      <div className="mt-6">
        <p className="text-[13.5px] font-semibold">Probabilidad de atraso por escenario</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {SCENARIOS.map((scenario, i) => (
            <div key={scenario.id}>
              <div className="mb-1.5 flex justify-between text-[13px]">
                <span className="text-muted">{scenario.label}</span>
                <span className="tnum font-semibold">
                  {formatPercent(selected.p_late[scenario.id] ?? 0)}
                </span>
              </div>
              <ProgressBar
                value={selected.p_late[scenario.id] ?? 0}
                color={scenario.color}
                delay={i * 0.05}
              />
            </div>
          ))}
        </div>
      </div>

      <InstallmentTable installments={selected.installments} graceMonths={graceMonths} />
    </Step>
  );
}
