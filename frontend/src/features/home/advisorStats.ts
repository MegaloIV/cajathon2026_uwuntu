import type { EvaluationSummary } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";

// La lista de evaluaciones no trae el semáforo: se calcula con la probabilidad de atraso del
// cronograma recomendado y los mismos umbrales que usa la API para el semáforo del asesor
// (backend/app/api/credit_assessment.py: P_LATE_AMBER y P_LATE_RED). Aquí no entran la
// central de riesgos ni la alerta temprana, que solo están en el detalle.
const LATE_AMBER = 0.15;
const LATE_RED = 0.4;

export type Light = "green" | "amber" | "red";

export const LIGHT: Record<Light, { label: string; tone: Tone }> = {
  green: { label: "bajo", tone: "ok" },
  amber: { label: "medio", tone: "warn" },
  red: { label: "alto", tone: "bad" },
};

export const lightOf = (pLate: number): Light =>
  pLate >= LATE_RED ? "red" : pLate >= LATE_AMBER ? "amber" : "green";

const limaMonth = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Lima",
  year: "numeric",
  month: "2-digit",
});

/** Mes de Lima ("YYYY-MM") de una fecha ISO o de un Date. */
export const monthKey = (date: string | Date) => limaMonth.format(new Date(date)).slice(0, 7);

export type MonthSummary = {
  count: number;
  amount: number;
  averageAmount: number | null;
  averageLate: number | null;
  red: number;
  amber: number;
};

/** Totales del mes: cuántas, monto, atraso promedio y cuántas en rojo o ámbar. */
export function summarizeMonth(items: EvaluationSummary[], month: string): MonthSummary {
  const inMonth = items.filter((e) => monthKey(e.created_at) === month);
  const amounts = inMonth.flatMap((e) => (e.amount === null ? [] : [e.amount]));
  const lates = inMonth.flatMap((e) => (e.p_late_weighted === null ? [] : [e.p_late_weighted]));
  const amount = amounts.reduce((sum, a) => sum + a, 0);
  const lights = lates.map(lightOf);
  return {
    count: inMonth.length,
    amount,
    averageAmount: amounts.length ? amount / amounts.length : null,
    averageLate: lates.length ? lates.reduce((sum, p) => sum + p, 0) / lates.length : null,
    red: lights.filter((l) => l === "red").length,
    amber: lights.filter((l) => l === "amber").length,
  };
}

/** Plan B que espera algo del asesor: la respuesta del cliente o la confirmación. */
export const PENDING_PLAN_B = new Set<EvaluationSummary["plan_b_status"]>(["offered", "accepted"]);

export const PLAN_B_NEXT: Partial<Record<EvaluationSummary["plan_b_status"], string>> = {
  offered: "Falta la respuesta del cliente",
  accepted: "El cliente aceptó: falta confirmarlo",
};
