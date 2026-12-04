import type { RiskLevel } from "@/api/types";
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
