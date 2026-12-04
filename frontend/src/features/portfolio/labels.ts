import type { PortfolioResult, Scenario } from "@/api/types";

export const SCHEDULE_LABEL: Record<PortfolioResult["kind"], string> = {
  fixed: "Cuota fija",
  seasonal: "Estacional",
  seasonal_plan_b: "Estacional + plan B",
};

export const SCHEDULE_DETAIL: Record<PortfolioResult["kind"], string> = {
  fixed: "El cronograma de siempre: la misma cuota todos los meses.",
  seasonal: "Cuotas según la temporada y el ciclo del negocio.",
  seasonal_plan_b: "Estacional, con el plan B activado y aceptado por el cliente.",
};

export const SCENARIO_OPTIONS: { value: Scenario; label: string; detail: string }[] = [
  { value: "normal", label: "Año normal", detail: "Sin impacto climático." },
  { value: "heavy_rains", label: "Lluvias fuertes", detail: "Lluvias por encima de lo normal." },
  { value: "strong_nino", label: "Niño fuerte", detail: "Fenómeno El Niño fuerte." },
  {
    value: "extreme_nino",
    label: "Niño extraordinario",
    detail: "El peor caso: Niño extraordinario.",
  },
];
