import type { EnfenStatus, RiskLevel, Scenario } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";

export const ENFEN_LABEL: Record<EnfenStatus["status"], string> = {
  inactive: "No activo",
  watch: "Vigilancia",
  alert: "Alerta",
};

export const ENFEN_TONE: Record<EnfenStatus["status"], Tone> = {
  inactive: "ok",
  watch: "warn",
  alert: "bad",
};

export const ENFEN_DETAIL: Record<EnfenStatus["status"], string> = {
  inactive: "Sin aviso de El Niño: los cronogramas siguen solo la temporada.",
  watch: "En vigilancia: el plan B aún no se habilita, pero conviene ofrecerlo al evaluar.",
  alert: "Con alerta oficial, el plan B se puede ofrecer en las zonas de riesgo alto.",
};

export const MAGNITUDE_LABEL: Record<NonNullable<EnfenStatus["expected_magnitude"]>, string> = {
  weak: "débil",
  moderate: "moderada",
  strong: "fuerte",
  extraordinary: "extraordinaria",
};

export const SCENARIO_LABEL: Record<Scenario, string> = {
  normal: "Año normal",
  heavy_rains: "Lluvias fuertes",
  strong_nino: "Niño fuerte",
  extreme_nino: "Niño extraordinario",
};

export const SCENARIO_COLOR: Record<Scenario, string> = {
  normal: "var(--scenario-normal)",
  heavy_rains: "var(--scenario-rains)",
  strong_nino: "var(--scenario-strong)",
  extreme_nino: "var(--scenario-extreme)",
};

export const SCENARIO_ORDER: Scenario[] = ["normal", "heavy_rains", "strong_nino", "extreme_nino"];

export const RISK_LABEL: Record<RiskLevel, string> = {
  low: "Riesgo bajo",
  medium: "Riesgo medio",
  high: "Riesgo alto",
};

export const RISK_TONE: Record<RiskLevel, Tone> = { low: "ok", medium: "warn", high: "bad" };

export const RISK_COLOR: Record<RiskLevel, string> = {
  low: "var(--ok)",
  medium: "var(--warn)",
  high: "var(--bad)",
};

export const SCHEDULE_LABEL = {
  fixed: "Cuota fija",
  seasonal: "Estacional",
  seasonal_plan_b: "Estacional + plan B",
} as const;
