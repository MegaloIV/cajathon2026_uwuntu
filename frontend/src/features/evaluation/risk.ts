import type { Schedule } from "@/api/types";

/**
 * Presión de pago de un cronograma: probabilidad de que alguna cuota supere el excedente de ese
 * mes, sin ahorro previo. `null` si la respuesta no la trae (evaluaciones guardadas antes de
 * que la API la calculara): así no se muestra un 0 % que no es cierto.
 */
export function paymentPressure(
  schedule: Schedule,
): { weighted: number; byScenario: Record<string, number> } | null {
  const byScenario = schedule.p_payment_pressure;
  if (!byScenario || Object.keys(byScenario).length === 0) return null;
  return { weighted: schedule.p_payment_pressure_weighted, byScenario };
}
