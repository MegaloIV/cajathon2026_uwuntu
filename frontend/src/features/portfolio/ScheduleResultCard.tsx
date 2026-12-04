import type { PortfolioResult } from "@/api/types";
import { AnimatedNumber } from "@/components/ui/AnimatedNumber";
import { Card } from "@/components/ui/Card";
import { Gauge } from "@/components/ui/Gauge";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { StatusPill } from "@/components/ui/StatusPill";
import { cx } from "@/lib/cx";
import { formatPercent, formatSoles } from "@/lib/format";
import { SCHEDULE_DETAIL, SCHEDULE_LABEL } from "./labels";

type ScheduleResultCardProps = {
  result: PortfolioResult;
  fixed?: PortfolioResult;
  best: boolean;
};

export function ScheduleResultCard({ result, fixed, best }: ScheduleResultCardProps) {
  const isFixed = result.kind === "fixed";
  const pvGap = fixed ? result.total_lender_pv - fixed.total_lender_pv : 0;
  const lateGap = fixed ? result.pct_late - fixed.pct_late : 0;
  return (
    <Card className={cx("flex h-full flex-col p-5 sm:p-6", best && "ring-2 ring-brand")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-display text-[19px] font-bold tracking-[-0.01em]">
            {SCHEDULE_LABEL[result.kind]}
          </h3>
          <p className="mt-0.5 text-[13px] leading-snug text-muted">
            {SCHEDULE_DETAIL[result.kind]}
          </p>
        </div>
        {best && <StatusPill tone="brand">Menos atrasos</StatusPill>}
      </div>

      <div className="mt-5 flex justify-center">
        <Gauge value={Math.min(1, result.pct_late * 4)} size={170} thickness={16}>
          <p className="tnum font-display text-[30px] font-bold leading-none tracking-[-0.03em]">
            <AnimatedNumber
              value={result.pct_late * 100}
              format={(n) => `${n.toFixed(1).replace(".", ",")} %`}
            />
          </p>
          <p className="mt-1 text-[12.5px] text-muted">de la cartera en atraso</p>
        </Gauge>
      </div>
      <div className="mx-auto mt-1 flex w-[170px] justify-between text-[11.5px] text-faint">
        <span>0 %</span>
        <span>25 % o más</span>
      </div>
      {!isFixed && fixed && (
        <p className="mt-2 text-center text-[12.5px] text-muted">
          {Math.abs(lateGap) < 0.0005
            ? "Igual que la cuota fija"
            : `${lateGap < 0 ? "−" : "+"}${(Math.abs(lateGap) * 100).toFixed(1).replace(".", ",")} puntos frente a la cuota fija`}
        </p>
      )}

      <div className="mt-5 space-y-4">
        <div>
          <div className="mb-1.5 flex items-baseline justify-between gap-2 text-[13px]">
            <span className="font-semibold">Presión de pago</span>
            <span className="tnum font-semibold">
              {formatPercent(result.pct_payment_pressure, 1)}
            </span>
          </div>
          <ProgressBar value={result.pct_payment_pressure} height={8} color="var(--warn)" />
          <p className="mt-1 text-[12px] text-muted">
            Clientes con riesgo de no poder pagar una cuota sin ahorro previo.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-[20px] bg-sunken p-3.5">
            <p className="text-[12px] text-muted">Refinanciaciones evitadas</p>
            <p className="tnum mt-0.5 font-display text-[22px] font-bold">
              {isFixed ? "—" : result.refinancings_avoided}
            </p>
          </div>
          <div className="rounded-[20px] bg-sunken p-3.5">
            <p className="text-[12px] text-muted">VP para la Caja</p>
            <p className="tnum mt-0.5 font-display text-[16px] font-bold leading-[1.8]">
              {formatSoles(result.total_lender_pv)}
            </p>
          </div>
        </div>
        {!isFixed && fixed && (
          <p className="tnum text-[12.5px] text-muted">
            {Math.abs(pvGap) < 0.5
              ? "Mismo valor presente que la cuota fija."
              : `${pvGap > 0 ? "+" : "−"}${formatSoles(Math.abs(pvGap))} de valor presente frente a la cuota fija.`}
          </p>
        )}
      </div>
    </Card>
  );
}
