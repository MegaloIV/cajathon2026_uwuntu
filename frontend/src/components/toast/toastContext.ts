import { createContext } from "react";

export type Toast = { id: number; title: string; detail?: string; tone?: "ok" | "alert" | "info" };

export type ToastApi = {
  toasts: Toast[];
  notify: (toast: Omit<Toast, "id">) => void;
  dismiss: (id: number) => void;
};

export const ToastContext = createContext<ToastApi | null>(null);
