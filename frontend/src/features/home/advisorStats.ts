import type { EvaluationSummary } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";

// Cada fila de GET /evaluations trae su semáforo (`light`), calculado por la API con la
// probabilidad de atraso del cronograma recomendado y los umbrales configurables
// (POLICY_AMBER_P_LATE y POLICY_RED_P_LATE, docs/supuestos-a-validar.md). Aquí no entran la
// central de riesgos ni la alerta temprana, que solo están en el detalle. Estos umbrales son
// solo el respaldo para una API anterior que aún no manda `light`.
const FALLBACK_LATE_AMBER = 0.15;
const FALLBACK_LATE_RED = 0.4;

export type Light = "green" | "amber" | "red";

export const LIGHT: Record<Light, { label: string; tone: Tone }> = {
  green: { label: "bajo", tone: "ok" },
  amber: { label: "medio", tone: "warn" },
  red: { label: "alto", tone: "bad" },
};

const lightOf = (pLate: number): Light =>
  pLate >= FALLBACK_LATE_RED ? "red" : pLate >= FALLBACK_LATE_AMBER ? "amber" : "green";

/** Semáforo de una evaluación: el de la API y, si no viene, por su probabilidad de atraso. */
export const evaluationLight = (e: EvaluationSummary): Light | null =>
  e.light ?? (e.p_late_weighted === null ? null : lightOf(e.p_late_weighted));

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
  const lights = inMonth.map(evaluationLight);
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
