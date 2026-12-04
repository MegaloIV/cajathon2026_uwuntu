import { useCallback, useEffect, useState } from "react";
import { errorMessage } from "@/lib/errorMessage";

type ResourceState<T> = { data: T | null; error: string | null; loading: boolean };

/**
 * Carga un recurso de la API con estados de carga y error.
 *
 * `refreshKey`: si cambia, se vuelve a pedir sin borrar lo que ya se muestra (por ejemplo, la
 * versión del estado ENFEN: al cambiarlo el gerente, las vistas que dependen de él se refrescan).
 */
export function useApiResource<T>(load: () => Promise<T>, refreshKey?: unknown) {
  const [state, setState] = useState<ResourceState<T>>({ data: null, error: null, loading: true });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    load()
      .then((data) => active && setState({ data, error: null, loading: false }))
      .catch((error: unknown) => {
        if (!active) return;
        setState({ data: null, error: errorMessage(error), loading: false });
      });
    return () => {
      active = false;
    };
  }, [load, attempt, refreshKey]);

  const reload = useCallback(() => {
    setState((current) => ({ ...current, loading: true, error: null }));
    setAttempt((n) => n + 1);
  }, []);

  return { ...state, reload };
}
