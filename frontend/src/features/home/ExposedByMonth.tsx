import { motion, useReducedMotion } from "motion/react";
import { useMemo } from "react";
import type { PlanningRow } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { cx } from "@/lib/cx";
import { formatMonthLong, formatSoles, MONTH_SHORT, monthOf } from "@/lib/format";
import { EASE_OUT } from "@/lib/motion";

type ExposedByMonthProps = { rows: PlanningRow[]; loading: boolean; error: string | null };

const HIGH_RISK = 0.6;
const compact = new Intl.NumberFormat("es-PE", { notation: "compact", maximumFractionDigits: 1 });

export function ExposedByMonth({ rows, loading, error }: ExposedByMonthProps) {
  const reduced = useReducedMotion();
  const months = useMemo(() => {
    const byMonth = new Map<string, { total: number; high: Set<string> }>();
    for (const row of rows) {
      const entry = byMonth.get(row.month) ?? { total: 0, high: new Set<string>() };
      entry.total += row.exposed_portfolio;
      if (row.risk >= HIGH_RISK) entry.high.add(row.zone);
      byMonth.set(row.month, entry);
    }
    return [...byMonth.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(0, 12)
      .map(([month, { total, high }]) => ({ month, total, high: high.size }));
  }, [rows]);

  const peak = months.reduce((best, m) => (m.total > (best?.total ?? -1) ? m : best), months[0]);
  const max = peak?.total || 1;

  return (
    <Card className="h-full p-5 sm:p-7">
      <h2 className="font-display text-[20px] font-bold tracking-[-0.015em]">
        Cartera expuesta por mes
      </h2>
      <p className="mt-0.5 text-[13.5px] text-muted">
        {peak
          ? `El mes más cargado es ${formatMonthLong(peak.month)}: ${formatSoles(peak.total)} expuestos.`
          : "Cuánto de la cartera queda expuesto al clima en los próximos meses."}
      </p>

      {error ? (
        <div className="mt-5">
          <Notice tone="error">{error}</Notice>
        </div>
      ) : (
        <div
          className="mt-6 flex h-[168px] items-end gap-1.5 sm:gap-2"
          role="img"
          aria-label="Cartera expuesta por mes"
        >
          {(loading ? Array.from({ length: 12 }, () => null) : months).map((m, i) => {
            const isPeak = m != null && m.month === peak?.month;
            return (
              <div
                key={m?.month ?? i}
                className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1.5"
              >
                {m && (
                  <span
                    className={cx(
                      "tnum text-[10.5px] font-semibold",
                      isPeak ? "text-brand-ink" : "text-faint max-sm:hidden",
                    )}
                  >
                    {compact.format(m.total)}
                  </span>
                )}
                <motion.span
                  className={cx(
                    "block w-full origin-bottom rounded-[8px]",
                    !m
                      ? "animate-pulse bg-sunken"
                      : isPeak
                        ? "bg-brand"
                        : m.high
                          ? "bg-rose"
                          : "bg-[#eadfdd]",
                  )}
                  style={{
                    height: m
                      ? `${Math.max(4, (m.total / max) * 120)}px`
                      : `${30 + ((i * 37) % 70)}px`,
                  }}
                  initial={{ scaleY: reduced ? 1 : 0 }}
                  animate={{ scaleY: 1 }}
                  transition={{ duration: 0.6, ease: EASE_OUT, delay: 0.03 * i }}
                  title={m ? `${formatMonthLong(m.month)}: ${formatSoles(m.total)}` : undefined}
                />
                <span
                  className={cx("text-[11px] font-semibold", isPeak ? "text-ink" : "text-muted")}
                >
                  {m ? MONTH_SHORT[monthOf(m.month) - 1] : " "}
                </span>
              </div>
            );
          })}
        </div>
      )}
      <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-rose" /> Con zonas en riesgo alto
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#eadfdd]" /> Sin zonas en riesgo alto
        </span>
      </div>
    </Card>
  );
}
