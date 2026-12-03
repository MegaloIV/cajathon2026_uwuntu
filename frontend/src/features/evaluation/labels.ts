import type { CyclePhase, PlanBAction, PlanBStatus, Schedule } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";

export const SECTOR_LABEL: Record<string, string> = {
  agriculture: "Agricultura",
  agroexport: "Agroexportación",
  apparel: "Confecciones",
  bakery: "Panadería",
  construction: "Construcción",
  fishing: "Pesca",
  footwear: "Calzado y cuero",
  furniture: "Muebles",
  livestock: "Ganadería",
  manufacturing: "Manufactura",
  metalworking: "Metalmecánica",
  printing: "Imprenta",
  retail: "Comercio",
  services: "Servicios",
  tourism: "Turismo",
};

export const SCHEDULE_LABEL: Record<Schedule["kind"], string> = {
  fixed: "Cuota fija",
  seasonal: "Estacional",
  seasonal_plan_b: "Estacional + plan B",
};

export const SCENARIOS: { id: keyof Schedule["p_late"]; label: string; color: string }[] = [
  { id: "normal", label: "Año normal", color: "var(--scenario-normal)" },
  { id: "heavy_rains", label: "Lluvias fuertes", color: "var(--scenario-rains)" },
  { id: "strong_nino", label: "Niño fuerte", color: "var(--scenario-strong)" },
  { id: "extreme_nino", label: "Niño extraordinario", color: "var(--scenario-extreme)" },
];

export const PHASE: Record<CyclePhase, { label: string; detail: string }> = {
  rising: {
    label: "En subida",
    detail: "Sus ventas vienen subiendo: los próximos pagos pueden ser mayores.",
  },
  peak: {
    label: "En la cima",
    detail:
      "Está en su mejor momento: después viene la bajada, no conviene fijarle la cuota de hoy.",
  },
  falling: {
    label: "En bajada",
    detail:
      "Sus ventas van a bajar: una cuota fija con lo de hoy lo ahogaría en los próximos meses.",
  },
  valley: {
    label: "En el valle",
    detail: "Está en su punto más bajo: pagará poco ahora y más cuando el negocio se levante.",
  },
  flat: {
    label: "Parejo",
    detail: "Ingreso parejo todo el año: el cronograma sale casi igual a una cuota fija.",
  },
};

export const WARNING_TONE: Record<"low" | "medium" | "high", Tone> = {
  low: "ok",
  medium: "warn",
  high: "bad",
};

export const WARNING_LABEL: Record<"low" | "medium" | "high", string> = {
  low: "Riesgo bajo",
  medium: "Riesgo medio",
  high: "Riesgo alto",
};

export const PLAN_B_STATUS: Record<PlanBStatus, { label: string; tone: Tone }> = {
  not_offered: { label: "Sin ofrecer", tone: "neutral" },
  offered: { label: "Ofrecido al cliente", tone: "warn" },
  accepted: { label: "Aceptado por el cliente", tone: "brand" },
  rejected: { label: "El cliente no lo quiso", tone: "neutral" },
  confirmed: { label: "Confirmado", tone: "ok" },
  reverted: { label: "Revertido", tone: "neutral" },
};

export const PLAN_B_ACTION: Record<PlanBAction, string> = {
  offer: "Ofrecer la simulación",
  accept: "El cliente acepta",
  reject: "El cliente no acepta",
  confirm: "Confirmar plan B",
  revert: "Revertir a pedido del cliente",
};
