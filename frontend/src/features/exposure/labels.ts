import type { RiskLevel } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";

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

export type SortKey = "exposure" | "portfolio" | "companies" | "name";

export const SORT_OPTIONS: { value: SortKey; label: string }[] = [
  { value: "exposure", label: "Exposición" },
  { value: "portfolio", label: "% de cartera expuesta" },
  { value: "companies", label: "Empresas activas" },
  { value: "name", label: "Nombre" },
];
