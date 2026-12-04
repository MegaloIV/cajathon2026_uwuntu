import type { CreditBureau, ExpectedEvent, SbsRating } from "@/api/types";

/** Récord en las centrales de riesgo como lo llena el asesor; "" = sin registrar. */
export type CreditBureauState = { rating: SbsRating | ""; overdue: boolean };

export const EMPTY_CREDIT_BUREAU: CreditBureauState = { rating: "", overdue: false };

/** Lo que se envía a la API; null si el asesor no registró la calificación. */
export const toCreditBureau = (state: CreditBureauState): CreditBureau | null =>
  state.rating ? { sbs_rating: state.rating, has_overdue_debts: state.overdue } : null;

/** Evento esperado como lo llena el asesor. */
export type EventDraft = {
  id: number;
  description: string;
  startMonth: string;
  durationMonths: number;
  dropPercent: number; // cuánto baja el ingreso, en positivo (30 = −30 %)
};

/** Lo que se envía a la API: la baja va en negativo y la descripción nunca vacía. */
export const toExpectedEvent = (e: EventDraft): ExpectedEvent => ({
  description: e.description.trim() || "Evento sin descripción",
  start_month: e.startMonth,
  duration_months: Math.max(1, e.durationMonths),
  income_change_percent: -Math.min(100, Math.max(1, e.dropPercent)),
});
