import type { BusinessCycle } from "@/api/types";
import { Step } from "@/components/ui/Step";
import { Wave } from "@/components/ui/Wave";
import { formatMonth, MONTH_NAMES, MONTH_SHORT, monthOf } from "@/lib/format";
import { PHASE } from "./labels";

export function CycleSection({ cycle, number }: { cycle: BusinessCycle; number: number }) {
  const phase = PHASE[cycle.current_phase];
  const highs = cycle.months.filter((m) => m.factor >= 1.08).map((m) => formatMonth(m.month));
  const lows = cycle.months.filter((m) => m.factor <= 0.92).map((m) => formatMonth(m.month));
  return (
    <Step
      number={number}
      title="Ciclo del negocio"
      detail="Cuánto vende cada mes frente a un mes promedio, desde hoy y por los próximos 12 meses."
    >
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="rounded-[28px] bg-sunken p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-[13.5px] font-semibold">Ciclo proyectado</p>
            <p className="text-[12px] text-muted">1 = mes promedio</p>
          </div>
          <div className="mt-3">
            <Wave
              values={cycle.months.map((m) => m.factor)}
              height={150}
              fill="var(--brand-soft)"
              labels={cycle.months.map((m) => MONTH_SHORT[monthOf(m.month) - 1][0])}
              highlight={[0]}
            />
          </div>
          <p className="mt-3 text-[12px] leading-relaxed text-muted">
            Vende más en {highs.length ? highs.join(", ") : "ningún mes marcado"} y menos en{" "}
            {lows.length ? lows.join(", ") : "ningún mes marcado"}.
          </p>
        </div>
        <div className="rounded-[28px] bg-brand p-5 text-white">
          <p className="text-[13px] font-medium text-white/85">
            Hoy, {MONTH_NAMES[monthOf(cycle.evaluation_month) - 1]}, el negocio está
          </p>
          <p className="mt-1 font-display text-[30px] font-bold leading-tight tracking-[-0.02em]">
            {phase.label}
          </p>
          <p className="mt-2 text-[13.5px] leading-relaxed text-white/90">{phase.detail}</p>
        </div>
      </div>
    </Step>
  );
}
