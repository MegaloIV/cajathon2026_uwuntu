import { useCallback, useEffect, useState } from "react";
import { errorMessage } from "@/lib/errorMessage";

type ResourceState<T> = { data: T | null; error: string | null; loading: boolean };

export function useApiResource<T>(load: () => Promise<T>) {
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
  }, [load, attempt]);

  const reload = useCallback(() => {
    setState((current) => ({ ...current, loading: true, error: null }));
    setAttempt((n) => n + 1);
  }, []);

  return { ...state, reload };
}
