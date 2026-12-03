import { motion } from "motion/react";
import type { Installment } from "@/api/types";
import { cx } from "@/lib/cx";
import { formatMonth, formatSoles } from "@/lib/format";
import { EASE_OUT } from "@/lib/motion";

type InstallmentBarsProps = {
  installments: Installment[];
  reference?: { amount: number; label: string };
  graceMonths?: string[];
};

export function InstallmentBars({
  installments,
  reference,
  graceMonths = [],
}: InstallmentBarsProps) {
  const max = Math.max(reference?.amount ?? 0, ...installments.map((i) => i.amount), 1);
  const average = installments.reduce((sum, i) => sum + i.amount, 0) / (installments.length || 1);
  return (
    <div className="mt-6">
      <div className="relative flex h-[150px] items-end gap-[3px]">
        {installments.map((installment, index) => {
          const grace = graceMonths.includes(installment.month);
          const high = installment.amount > average * 1.1;
          return (
            <motion.div
              key={installment.month}
              title={`${formatMonth(installment.month)} · ${formatSoles(installment.amount)}`}
              className={cx(
                "flex-1 origin-bottom rounded-b-[2px] rounded-t-[6px]",
                grace || installment.interest_only
                  ? "bg-sep-strong"
                  : high
                    ? "bg-brand"
                    : "bg-[#ff8a75]",
              )}
              style={{ height: `${Math.max(3, (installment.amount / max) * 100)}%` }}
              initial={{ scaleY: 0 }}
              animate={{ scaleY: 1 }}
              transition={{ duration: 0.5, ease: EASE_OUT, delay: Math.min(index, 24) * 0.02 }}
            />
          );
        })}
        {reference && (
          <div
            className="pointer-events-none absolute inset-x-0 border-t-2 border-dashed border-ink/40"
            style={{ bottom: `${(reference.amount / max) * 100}%` }}
          >
            <span className="absolute -top-6 right-0 rounded-full bg-white px-2.5 py-0.5 text-[11.5px] font-semibold text-muted shadow-sm">
              {reference.label} {formatSoles(reference.amount)}
            </span>
          </div>
        )}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-brand" />
          Cuota alta
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#ff8a75]" />
          Cuota normal
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-sep-strong" />
          Gracia o solo intereses
        </span>
      </div>
    </div>
  );
}
