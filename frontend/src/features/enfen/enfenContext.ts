import { createContext } from "react";
import type { EnfenStatus, EnfenStatusUpdate } from "@/api/types";

export type EnfenApi = {
  data: EnfenStatus | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
  /** Solo gerentes: cambia el estado oficial y avisa a toda la app. */
  update: (change: EnfenStatusUpdate) => Promise<EnfenStatus>;
  /**
   * Sube con cada cambio del estado. Las vistas que dependen del ENFEN (escenarios,
   * planificación) lo pasan como `refreshKey` de `useApiResource` para volver a pedir sus datos.
   */
  version: number;
};

export const EnfenContext = createContext<EnfenApi | null>(null);
