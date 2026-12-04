import type { RestructuringOption } from "@/api/types";
import { formatMonthLong, formatSoles } from "@/lib/format";
import { summarizeInstallments } from "@/lib/installmentSummary";
import type { RestructuringContract } from "./types";

const KIND_FOR_CLIENT: Record<RestructuringOption["kind"], string> = {
  reschedule: "reprogramación",
  refinance: "refinanciamiento",
};

const period = (installments: RestructuringOption["installments"]) =>
  `de ${formatMonthLong(installments[0].month)} a ${formatMonthLong(installments.at(-1)!.month)}`;

/** Texto para enviar al cliente la simulación elegida: sin jerga ni datos personales. */
export function offerText(option: RestructuringOption): string {
  return [
    `Propuesta de ${KIND_FOR_CLIENT[option.kind]} de su crédito`,
    "",
    `Nueva cuota: ${formatSoles(option.regular_installment)} al mes`,
    `Plazo: ${option.term_months} meses, ${period(option.installments)}`,
    "",
    "Sus cuotas:",
    ...summarizeInstallments(option.installments).map((line) => `• ${line}`),
    "",
    `Pagaría en total: ${formatSoles(option.client_total_cost)}`,
    "",
    "Es una simulación: su crédito no cambia hasta que usted la acepte.",
  ].join("\n");
}

/** Texto del contrato nuevo para el cliente: las condiciones que aceptó. */
export function contractText(contract: RestructuringContract): string {
  return [
    `Contrato ${contract.contract_number}: ${KIND_FOR_CLIENT[contract.kind]} de su crédito`,
    "",
    `Monto: ${formatSoles(contract.amount)}`,
    `Cuota: ${formatSoles(contract.regular_installment)} al mes`,
    `Plazo: ${contract.term_months} meses, ${period(contract.installments)}`,
    "",
    "Sus cuotas:",
    ...summarizeInstallments(contract.installments).map((line) => `• ${line}`),
    "",
    `Pagará en total: ${formatSoles(contract.client_total_cost)}`,
  ].join("\n");
}
