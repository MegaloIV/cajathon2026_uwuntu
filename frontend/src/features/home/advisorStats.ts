import type { EvaluationSummary } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";

// Cada fila de GET /evaluations trae su semáforo (`light`), calculado por la API con la
// probabilidad de atraso del cronograma recomendado y los umbrales configurables
// (POLICY_AMBER_P_LATE y POLICY_RED_P_LATE, docs/supuestos-a-validar.md). Aquí no entran la
// central de riesgos ni la alerta temprana, que solo están en el detalle. El frontend no
// repite los umbrales: si `light` es null (no hay probabilidad de atraso), no hay semáforo.

export type Light = "green" | "amber" | "red";

export const LIGHT: Record<Light, { label: string; tone: Tone }> = {
  green: { label: "bajo", tone: "ok" },
  amber: { label: "medio", tone: "warn" },
  red: { label: "alto", tone: "bad" },
};

/** Semáforo de una evaluación, tal como lo calcula la API. */
export const evaluationLight = (e: EvaluationSummary): Light | null => e.light;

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
