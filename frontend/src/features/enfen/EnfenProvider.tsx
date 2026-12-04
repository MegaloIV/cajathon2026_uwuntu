import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "@/api/endpoints";
import type { EnfenStatus, EnfenStatusUpdate } from "@/api/types";
import { errorMessage } from "@/lib/errorMessage";
import { EnfenContext, type EnfenApi } from "./enfenContext";

type State = { data: EnfenStatus | null; error: string | null; loading: boolean };

/**
 * Comparte el estado ENFEN con toda la app (una sola petición). Cuando el gerente lo cambia, la
 * respuesta del cambio pasa a ser el estado vigente y sube `version`, para que las vistas que
 * dependen de él (escenarios, planificación) se refresquen sin recargar la página.
 */
export function EnfenProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ data: null, error: null, loading: true });
  const [attempt, setAttempt] = useState(0);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    api
      .enfenStatus()
      .then((data) => active && setState({ data, error: null, loading: false }))
      .catch((error: unknown) => {
        if (active) setState({ data: null, error: errorMessage(error), loading: false });
      });
    return () => {
      active = false;
    };
  }, [attempt]);

  const reload = useCallback(() => {
    setState((current) => ({ ...current, loading: true, error: null }));
    setAttempt((n) => n + 1);
  }, []);

  const update = useCallback(async (change: EnfenStatusUpdate) => {
    const updated = await api.updateEnfenStatus(change);
    setState({ data: updated, error: null, loading: false });
    setVersion((v) => v + 1);
    return updated;
  }, []);

  const value = useMemo<EnfenApi>(
    () => ({ ...state, reload, update, version }),
    [state, reload, update, version],
  );
  return <EnfenContext.Provider value={value}>{children}</EnfenContext.Provider>;
}
