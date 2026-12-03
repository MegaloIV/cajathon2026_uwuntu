import type { RestructuringOption } from "@/api/types";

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
