import type { Installment, Schedule } from "@/api/types";
import { InstallmentBars } from "@/components/InstallmentBars";
import { InstallmentTable } from "@/components/InstallmentTable";
import { PrintArea } from "@/components/PrintArea";
import { ShareActions } from "@/components/ShareActions";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Segmented } from "@/components/ui/Segmented";
import { Stat } from "@/components/ui/Stat";
import { Step } from "@/components/ui/Step";
import { useState } from "react";
import { formatMonth, formatPercent, formatSoles } from "@/lib/format";
import { SCENARIOS, SCHEDULE_LABEL } from "./labels";
import { paymentPressure } from "./risk";
import { scheduleShareText } from "./shareText";

const PRINT_ID = "print-schedule";

// Las dos medidas de riesgo, por escenario: si el cliente ahorra o si no ahorra.
type RiskMeasure = "late" | "pressure";
const MEASURE_LABEL: Record<RiskMeasure, string> = {
  late: "Si guarda lo que le sobra",
  pressure: "Si no guarda nada",
};
const MEASURE_DETAIL: Record<RiskMeasure, string> = {
  late: "Probabilidad de atraso: lo ahorrado en los meses buenos paga los flojos.",
  pressure:
    "Presión de pago: probabilidad de que alguna cuota no quepa en lo que entra ese mes, sin ahorro.",
};

type SchedulesSectionProps = {
  schedules: Schedule[];
  kind: Schedule["kind"];
  onKindChange: (kind: Schedule["kind"]) => void;
  /** Monto del crédito, para el texto que se envía al cliente. Si falta, el texto no lo menciona. */
  amount?: number;
};

export function SchedulesSection({ schedules, kind, onKindChange, amount }: SchedulesSectionProps) {
  const [measure, setMeasure] = useState<RiskMeasure>("late");
  // Sin oferta de plan B, "estacional + plan B" repite el estacional: no se muestra.
  const visible = schedules.filter((s) => s.kind !== "seasonal_plan_b" || s.plan_b);
  const selected =
    visible.find((s) => s.kind === kind) ??
    visible.find((s) => s.kind === "seasonal") ??
    visible[0];
  const fixed = schedules.find((s) => s.kind === "fixed");
  const noPlanB = visible.length < schedules.length;
  const graceMonths = selected.grace_period?.months ?? [];
  const interestOnly = new Set(
    selected.installments.filter((i) => i.interest_only).map((i) => i.month),
  );
  // Con plan B, lo que cambia son las cuotas si el cliente lo acepta: esas se muestran.
  const planB = selected.kind === "seasonal_plan_b" ? selected.plan_b : null;
  const installments: Installment[] = planB
    ? planB.installments_if_accepted.map((i) => ({
        month: i.month,
        amount: i.amount,
        interest_only: interestOnly.has(i.month),
      }))
    : selected.installments;
  const totalCost = planB
    ? installments.reduce((sum, i) => sum + i.amount, 0)
    : selected.client_total_cost;
  const extraCost = fixed ? totalCost - fixed.client_total_cost : 0;
  const pressure = paymentPressure(selected);
  const fixedPressure = fixed ? paymentPressure(fixed) : null;
  const byScenario = measure === "late" ? selected.p_late : (pressure?.byScenario ?? null);
  // Si al cliente le alcanza todos los meses, el optimizador deja la misma cuota que la fija.
  const sameAsFixed =
    selected.kind !== "fixed" &&
    fixed !== undefined &&
    installments.length === fixed.installments.length &&
    installments.every((i, n) => Math.abs(i.amount - fixed.installments[n].amount) < 0.5);

  return (
    <PrintArea id={PRINT_ID} title={`Simulación de cronograma · ${SCHEDULE_LABEL[selected.kind]}`}>
      <Step
        title="Cronogramas"
        detail={
          noPlanB
            ? "La cuota fija de siempre y la estacional, según la temporada y el ciclo del negocio."
            : "Los tres que calcula el motor: la cuota fija de siempre, la estacional y la estacional con plan B."
        }
      >
        <div className="no-print">
          <Segmented
            label="Cronograma"
            value={selected.kind}
            onChange={onKindChange}
            options={visible.map((s) => ({ value: s.kind, label: SCHEDULE_LABEL[s.kind] }))}
          />
          {noPlanB && (
            <p className="mt-3 text-[13px] text-muted">
              Sin plan B para este crédito: la zona no tiene riesgo alto o el plan B no reduce la
              presión de pago en un Niño fuerte frente al cronograma estacional.
            </p>
          )}
          {sameAsFixed && (
            <p className="mt-3 text-[13px] text-muted">
              Aquí coincide con la cuota fija: al cliente le alcanza para pagarla todos los meses,
              también en la temporada floja.
            </p>
          )}
          {planB && (
            <p className="mt-3 text-[13px] text-muted">
              Cuotas si el cliente acepta el plan B, que se habilita con el aviso del ENFEN en{" "}
              {planB.activatable_months.map(formatMonth).join(", ")}. Mientras no lo acepte, rigen
              las del cronograma estacional.
            </p>
          )}
        </div>
        <p className="hidden text-[14px] print:block">
          Cronograma: <strong>{SCHEDULE_LABEL[selected.kind]}</strong> · {installments.length}{" "}
          cuotas{amount ? ` · monto ${formatSoles(amount)}` : ""}
        </p>

        <div className="print-keep">
          <InstallmentBars
            installments={installments}
            graceMonths={graceMonths}
            reference={
              fixed && selected.kind !== "fixed"
                ? { amount: fixed.installments[0]?.amount ?? 0, label: "Cuota fija" }
                : undefined
            }
          />
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Stat
            label="El cliente paga en total"
            value={formatSoles(totalCost)}
            detail={
              fixed && selected.kind !== "fixed"
                ? `${extraCost >= 0 ? "+" : "−"}${formatSoles(Math.abs(extraCost))} frente a la cuota fija`
                : `${installments.length} cuotas`
            }
          />
          <div className="print:hidden">
            <Stat
              label="Probabilidad de atraso"
              value={formatPercent(selected.p_late_weighted)}
              detail={
                fixed && selected.kind !== "fixed"
                  ? `Si guarda lo que le sobra. Cuota fija: ${formatPercent(fixed.p_late_weighted)}`
                  : "Si guarda lo que le sobra. Ponderada por los escenarios del ENFEN"
              }
              warning={selected.light === "red"}
            />
          </div>
          <div className="print:hidden">
            <Stat
              label="Presión de pago"
              value={pressure ? formatPercent(pressure.weighted) : "—"}
              detail={
                !pressure
                  ? "No se calculó en esta evaluación"
                  : fixedPressure && selected.kind !== "fixed"
                    ? `Si no guarda nada. Cuota fija: ${formatPercent(fixedPressure.weighted)}`
                    : "Si no guarda nada: alguna cuota no cabe en lo que entra ese mes"
              }
            />
          </div>
          <div className="print:hidden">
            <Stat
              label="La Caja recupera la mitad"
              value={
                selected.recovery_time_months
                  ? `Mes ${selected.recovery_time_months}`
                  : "Fuera del plazo"
              }
              detail="En valor presente"
            />
          </div>
          <div className="print:hidden">
            <Stat
              label="Valor presente para la Caja"
              value={formatSoles(selected.lender_pv)}
              detail={
                fixed && selected.kind !== "fixed"
                  ? selected.lender_pv >= fixed.lender_pv - 0.5
                    ? "No es menor que el de la cuota fija"
                    : "Menor que el de la cuota fija"
                  : "Lo que vale hoy lo que se cobra"
              }
            />
          </div>
        </div>

        {selected.grace_period && (
          <p className="mt-4 rounded-full bg-sunken px-5 py-3 text-[13.5px] font-medium text-muted">
            {selected.grace_period.kind === "full"
              ? "Gracia total"
              : "Gracia parcial (solo intereses)"}{" "}
            en {selected.grace_period.months.map(formatMonth).join(", ")}.
          </p>
        )}

        <div className="mt-6 print:hidden">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-[13.5px] font-semibold">Riesgo por escenario</p>
            <Segmented
              label="Medida de riesgo"
              value={measure}
              onChange={setMeasure}
              options={(Object.keys(MEASURE_LABEL) as RiskMeasure[]).map((m) => ({
                value: m,
                label: MEASURE_LABEL[m],
              }))}
            />
          </div>
          <p className="mt-2 text-[12.5px] text-muted">{MEASURE_DETAIL[measure]}</p>
          {byScenario ? (
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {SCENARIOS.map((scenario, i) => (
                <div key={scenario.id}>
                  <div className="mb-1.5 flex justify-between text-[13px]">
                    <span className="text-muted">{scenario.label}</span>
                    <span className="tnum font-semibold">
                      {formatPercent(byScenario[scenario.id] ?? 0)}
                    </span>
                  </div>
                  <ProgressBar
                    key={measure}
                    value={byScenario[scenario.id] ?? 0}
                    color={scenario.color}
                    delay={i * 0.05}
                  />
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-3 text-[13px] text-muted">
              Esta evaluación se guardó sin la presión de pago: vuelve a calcularla para verla.
            </p>
          )}
        </div>

        <InstallmentTable installments={installments} graceMonths={graceMonths} />

        <p className="mt-4 hidden text-[12px] text-muted print:block">
          Simulación referencial: las cuotas finales se confirman al aprobar el crédito.
        </p>
        <ShareActions
          className="mt-6"
          title={`Simulación de cronograma ${SCHEDULE_LABEL[selected.kind].toLowerCase()}`}
          text={scheduleShareText({ ...selected, installments }, amount)}
          printTarget={PRINT_ID}
        />
      </Step>
    </PrintArea>
  );
}
