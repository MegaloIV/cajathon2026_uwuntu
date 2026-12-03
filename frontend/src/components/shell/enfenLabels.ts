import type { EnfenStatus } from "@/api/types";

export const ENFEN_LABEL: Record<EnfenStatus["status"], string> = {
  inactive: "No activo",
  watch: "Vigilancia",
  alert: "Alerta",
};
