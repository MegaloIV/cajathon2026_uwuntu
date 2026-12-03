import { motion } from "motion/react";
import type { RestructuringOption } from "@/api/types";
import { cx } from "@/lib/cx";
import { formatSoles } from "@/lib/format";
import { OPTION_TEXT } from "./labels";

type OptionCardProps = { option: RestructuringOption; selected: boolean; onSelect: () => void };

export function OptionCard({ option, selected, onSelect }: OptionCardProps) {
  const text = OPTION_TEXT[option.kind];
  return (
    <motion.button
      layout
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={cx(
        "mt-3 block w-full rounded-[24px] p-5 text-left transition-colors",
        selected ? "bg-brand-soft ring-2 ring-brand" : "bg-sunken opacity-70 hover:opacity-100",
      )}
    >
      <div className="flex items-center justify-between">
        <p className="font-display text-[18px] font-bold">{text.title}</p>
        <p className="tnum font-display text-[18px] font-bold">
          {formatSoles(option.regular_installment)}
        </p>
      </div>
      <p className="mt-1 text-[13px] leading-snug text-muted">{text.detail}</p>
      <p className="mt-2 text-[12.5px] font-medium text-muted">
        {option.term_months} meses · paga en total {formatSoles(option.client_total_cost)}
      </p>
    </motion.button>
  );
}
