import { AnimatePresence } from "motion/react";
import { ToastItem } from "./ToastItem";
import { useToast } from "./useToast";

export function Toasts() {
  const { toasts } = useToast();
  return (
    <div className="no-print pointer-events-none fixed inset-x-0 bottom-[96px] z-[60] flex justify-center px-4 lg:bottom-6 lg:pl-[280px]">
      <div className="flex w-full max-w-[420px] flex-col gap-2">
        <AnimatePresence initial={false}>
          {toasts.map((toast) => (
            <ToastItem key={toast.id} toast={toast} />
          ))}
        </AnimatePresence>
      </div>
    </div>
  );
}
