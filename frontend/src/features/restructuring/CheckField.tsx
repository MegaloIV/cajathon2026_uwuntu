import { Check } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "@/lib/cx";

type CheckFieldProps = {
  checked: boolean;
  onChange: (checked: boolean) => void;
  children: ReactNode;
  className?: string;
};

/** Casilla grande para lo que el asesor tiene que confirmar (no se adivina, se marca). */
export function CheckField({ checked, onChange, children, className }: CheckFieldProps) {
  return (
    <label
      className={cx(
        "pressable flex cursor-pointer items-start gap-3 rounded-[24px] px-5 py-4 text-[14px] transition-colors",
        checked ? "bg-brand-soft text-brand-ink" : "bg-sunken",
        className,
      )}
    >
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden
        className={cx(
          "mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full ring-2 ring-inset transition-colors peer-focus-visible:ring-brand",
          checked ? "bg-brand text-white ring-brand" : "bg-white ring-sep-strong",
        )}
      >
        {checked && <Check size={13} strokeWidth={3} />}
      </span>
      <span className="font-medium leading-snug">{children}</span>
    </label>
  );
}
