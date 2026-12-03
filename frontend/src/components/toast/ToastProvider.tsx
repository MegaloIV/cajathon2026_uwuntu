import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";
import { ToastContext, type Toast } from "./toastContext";

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const sequence = useRef(0);

  const dismiss = useCallback(
    (id: number) => setToasts((list) => list.filter((t) => t.id !== id)),
    [],
  );
  const notify = useCallback((toast: Omit<Toast, "id">) => {
    const id = ++sequence.current;
    setToasts((list) => [...list.slice(-2), { ...toast, id }]);
  }, []);

  const value = useMemo(() => ({ toasts, notify, dismiss }), [toasts, notify, dismiss]);
  return <ToastContext.Provider value={value}>{children}</ToastContext.Provider>;
}
