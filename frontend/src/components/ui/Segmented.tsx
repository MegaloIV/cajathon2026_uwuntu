import { motion } from "motion/react";
import { useId, type ReactNode } from "react";
import { cx } from "@/lib/cx";

type SegmentedProps<T extends string> = {
  options: { value: T; label: ReactNode }[];
  value: T;
  onChange: (value: T) => void;
  label: string;
  className?: string;
};

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
  className = "",
}: SegmentedProps<T>) {
  const id = useId();
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cx("relative flex rounded-full bg-sunken p-1", className)}
    >
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(option.value)}
            className={cx(
              "relative z-0 flex-1 rounded-full px-3 py-2 text-[13.5px] max-sm:min-h-11 max-sm:px-2 max-sm:leading-tight font-semibold transition-colors duration-200 sm:px-4",
              active ? "text-ink" : "text-muted hover:text-ink",
            )}
          >
            {active && (
              <motion.span
                layoutId={`segment-${id}`}
                className="absolute inset-0 -z-10 rounded-full bg-white shadow-[0_1px_3px_rgba(20,10,10,0.12)]"
                transition={{ type: "spring", duration: 0.5, bounce: 0.22 }}
              />
            )}
            <span className="relative sm:whitespace-nowrap">{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}
