import { motion, useReducedMotion } from "motion/react";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "@/lib/cx";

type PrimaryButtonProps = {
  children: ReactNode;
  icon: LucideIcon;
  onClick?: () => void;
  type?: "button" | "submit";
  busy?: boolean;
  disabled?: boolean;
  className?: string;
};

export function PrimaryButton({
  children,
  icon: Icon,
  onClick,
  type = "button",
  busy,
  disabled,
  className = "",
}: PrimaryButtonProps) {
  const reduced = useReducedMotion();
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled || busy}
      className={cx(
        "pressable group flex h-16 w-full items-center justify-between rounded-full bg-brand pl-7 pr-2 text-[15.5px] font-semibold text-white enabled:hover:bg-brand-hover disabled:opacity-40",
        busy && "disabled:opacity-90",
        className,
      )}
    >
      {children}
      <span className="grid h-12 w-12 place-items-center rounded-full bg-white text-brand transition-transform duration-300 ease-[cubic-bezier(0.23,1,0.32,1)] group-hover:translate-x-0.5">
        <motion.span
          animate={busy && !reduced ? { rotate: 360 } : { rotate: 0 }}
          transition={busy ? { repeat: Infinity, duration: 0.9, ease: "linear" } : { duration: 0 }}
        >
          <Icon size={19} />
        </motion.span>
      </span>
    </button>
  );
}
