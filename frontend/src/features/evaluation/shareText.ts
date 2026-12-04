import type { Schedule } from "@/api/types";
import { formatSoles } from "@/lib/format";
import { formatMonthList, summarizeInstallments } from "@/lib/installmentSummary";

// Textos para enviar al cliente: sin jerga ("cuota", "meses", "monto") y sin nombres ni DNI.

const SCHEDULE_FOR_CLIENT: Record<Schedule["kind"], string> = {
  fixed: "la misma cuota todos los meses",
  seasonal: "cuotas que siguen la temporada de su negocio",
  seasonal_plan_b: "cuotas que siguen la temporada de su negocio, con un plan B de reserva",
};

const DISCLAIMER =
  "Es una simulación referencial: las cuotas finales se confirman al aprobar el crédito.";

const bullets = (lines: string[]) => lines.map((line) => `• ${line}`);

export function scheduleShareText(schedule: Schedule, amount?: number) {
  const lines = ["Simulación de su crédito en Caja Trujillo", ""];
  if (amount) lines.push(`Monto: ${formatSoles(amount)}`);
  lines.push(
    `Plazo: ${schedule.installments.length} meses`,
    `Tipo de cronograma: ${SCHEDULE_FOR_CLIENT[schedule.kind]}`,
    "",
    "Cuotas:",
    ...bullets(summarizeInstallments(schedule.installments)),
    "",
    `Total a pagar: ${formatSoles(schedule.client_total_cost)}`,
  );
  const grace = schedule.grace_period;
  if (grace && grace.months.length > 0)
    lines.push(
      `${grace.kind === "full" ? "Meses sin cuota (gracia)" : "Meses en que solo paga intereses"}: ${formatMonthList(grace.months)}`,
    );
  lines.push("", DISCLAIMER);
  return lines.join("\n");
}

export function planBShareText(planB: NonNullable<Schedule["plan_b"]>) {
  return [
    "Plan B de reserva para su crédito en Caja Trujillo",
    "",
    "Si hay un aviso oficial de El Niño costero o una emergencia en su zona, puede pagar una cuota menor por unos meses y ponerse al día después.",
    "",
    `• Cuota mínima: ${formatSoles(planB.minimum_installment)}`,
    `• Meses en que se puede usar: ${formatMonthList(planB.activatable_months)}`,
    `• Meses para ponerse al día: ${formatMonthList(planB.recovery_months)}`,
    "",
    "Cuotas si acepta el plan B:",
    ...bullets(summarizeInstallments(planB.installments_if_accepted)),
    "",
    "Solo se aplica si usted lo acepta. Mientras no lo acepte, paga las cuotas de su cronograma.",
    DISCLAIMER,
  ].join("\n");
}
