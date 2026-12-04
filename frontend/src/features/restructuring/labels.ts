import type { RestructuringOption } from "@/api/types";
import type { Tone } from "@/components/ui/StatusPill";
import type { RestructuringAction, RestructuringStatus } from "./types";

export const OPTION_TEXT: Record<RestructuringOption["kind"], { title: string; detail: string }> = {
  reschedule: {
    title: "Reprogramar",
    detail: "Mismo saldo capital, la cuota que puede pagar y más meses.",
  },
  refinance: {
    title: "Refinanciar",
    detail:
      "Toda la deuda pasa a un crédito nuevo, con hasta 3 meses de gracia. Queda reportado como refinanciado.",
  },
};

export const REQUEST_STATUS: Record<RestructuringStatus, { label: string; tone: Tone }> = {
  requested: { label: "Solicitada por el cliente", tone: "neutral" },
  offered: { label: "Simulación enviada", tone: "warn" },
  accepted: { label: "Aceptada por el cliente", tone: "brand" },
  rejected: { label: "El cliente no la quiso", tone: "neutral" },
  confirmed: { label: "Confirmada · contrato nuevo", tone: "ok" },
};

export const REQUEST_ACTION: Record<RestructuringAction, string> = {
  offer: "Ofrecer la simulación",
  accept: "El cliente aceptó",
  reject: "El cliente rechazó",
  confirm: "Confirmar y emitir contrato",
};
