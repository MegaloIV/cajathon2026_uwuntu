import { LoaderCircle, type LucideIcon } from "lucide-react";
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
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={cx(
        "pressable group flex h-16 w-full items-center justify-between rounded-full bg-brand pl-7 pr-2 text-[15.5px] font-semibold text-white enabled:hover:bg-brand-hover disabled:opacity-40",
        busy && "disabled:opacity-90",
        className,
      )}
    >
      {children}
      <span className="grid h-12 w-12 place-items-center rounded-full bg-white text-brand transition-transform duration-300 ease-[cubic-bezier(0.23,1,0.32,1)] group-hover:translate-x-0.5">
        {busy ? (
          // Mientras espera, un indicador de carga en vez de girar el ícono de la acción.
          <LoaderCircle size={19} className="motion-safe:animate-spin" aria-hidden />
        ) : (
          <Icon size={19} aria-hidden />
        )}
      </span>
    </button>
  );
}
