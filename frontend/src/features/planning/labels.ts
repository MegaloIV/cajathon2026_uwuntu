import type { CollectionAction, PlanningRow, RiskLevel } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";

// Mismos cortes que usa la API para el nivel de riesgo de una zona.
export const riskLevel = (risk: number): RiskLevel =>
  risk >= 0.6 ? "high" : risk >= 0.3 ? "medium" : "low";

export const RISK_LABEL: Record<RiskLevel, string> = {
  low: "Riesgo bajo",
  medium: "Riesgo medio",
  high: "Riesgo alto",
};

export const RISK_TONE: Record<RiskLevel, Tone> = { low: "ok", medium: "warn", high: "bad" };

export const RISK_CELL: Record<RiskLevel, string> = {
  low: "bg-ok-soft text-ok",
  medium: "bg-warn-soft text-warn",
  high: "bg-bad text-white",
};

export const RISK_BAR: Record<RiskLevel, string> = {
  low: "var(--ok)",
  medium: "var(--warn)",
  high: "var(--bad)",
};

export const ACTION_LABEL: Record<CollectionAction, string> = {
  offer_plan_b: "Ofrecer plan B",
  visit: "Visitar",
  call_before_due: "Llamar antes del vencimiento",
};

export const ACTION_TONE: Record<CollectionAction, Tone> = {
  offer_plan_b: "bad",
  visit: "warn",
  call_before_due: "neutral",
};

// Meta en soles: la de la API o, si la zona no tiene colocación registrada, la meta base que
// ingresa el gerente × el factor de la meta.
export const suggestedTarget = (row: PlanningRow, manualBase: number): number | null =>
  row.suggested_lending_target ?? (manualBase > 0 ? manualBase * row.lending_target_factor : null);
