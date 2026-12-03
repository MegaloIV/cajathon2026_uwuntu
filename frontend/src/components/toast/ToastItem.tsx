import { motion } from "motion/react";
import { CheckCircle2, CloudRain, Info, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/lib/cx";
import type { Toast } from "./toastContext";
import { useToast } from "./useToast";

const DURATION_MS = 5500;

export function ToastItem({ toast }: { toast: Toast }) {
  const { dismiss } = useToast();
  const [paused, setPaused] = useState(false);
  const remaining = useRef(DURATION_MS);
  const startedAt = useRef(0);

  useEffect(() => {
    const onVisibility = () => setPaused(document.hidden);
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  useEffect(() => {
    if (paused) return;
    startedAt.current = Date.now();
    const timer = setTimeout(() => dismiss(toast.id), remaining.current);
    return () => {
      clearTimeout(timer);
      remaining.current -= Date.now() - startedAt.current;
    };
  }, [paused, toast.id, dismiss]);

  const alert = toast.tone === "alert";
  const Icon = alert ? CloudRain : toast.tone === "ok" ? CheckCircle2 : Info;

  return (
    <motion.div
      layout
      role="status"
      initial={{ opacity: 0, y: 28, scale: 0.96, filter: "blur(6px)" }}
      animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
      exit={{ opacity: 0, y: 12, scale: 0.97, transition: { duration: 0.18 } }}
      transition={{ type: "spring", duration: 0.55, bounce: 0.25 }}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      drag="x"
      dragConstraints={{ left: 0, right: 0 }}
      dragElastic={0.6}
      onDragEnd={(_, info) => {
        if (Math.abs(info.offset.x) > 90 || Math.abs(info.velocity.x) > 500) dismiss(toast.id);
      }}
      className={cx(
        "pointer-events-auto flex w-full items-start gap-3 rounded-2xl p-3.5 pr-3 shadow-[0_12px_32px_-12px_rgba(20,10,10,0.25)]",
        alert ? "glass-red" : "glass",
      )}
    >
      <span
        className={cx(
          "grid h-9 w-9 shrink-0 place-items-center rounded-full",
          alert ? "bg-white/20" : "bg-brand-soft text-brand",
        )}
      >
        <motion.span
          initial={{ rotate: -90, scale: 0.5 }}
          animate={{ rotate: 0, scale: 1 }}
          transition={{ type: "spring", duration: 0.6, bounce: 0.4 }}
        >
          <Icon size={18} />
        </motion.span>
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-[14px] font-semibold leading-snug">{toast.title}</p>
        {toast.detail && (
          <p
            className={cx(
              "mt-0.5 text-[13px] leading-snug",
              alert ? "text-white/80" : "text-muted",
            )}
          >
            {toast.detail}
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={() => dismiss(toast.id)}
        aria-label="Cerrar aviso"
        className={cx(
          "pressable grid h-7 w-7 shrink-0 place-items-center rounded-full",
          alert ? "text-white/70 hover:bg-white/15" : "text-faint hover:bg-white/70 hover:text-ink",
        )}
      >
        <X size={15} />
      </button>
    </motion.div>
  );
}
