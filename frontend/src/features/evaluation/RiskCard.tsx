import type { SchedulesResponse } from "@/api/types";
import { AnimatedNumber } from "@/components/ui/AnimatedNumber";
import { Gauge } from "@/components/ui/Gauge";
import { formatPercent } from "@/lib/format";

export function RiskCard({ result }: { result: SchedulesResponse | null }) {
  const fixed = result?.schedules.find((s) => s.kind === "fixed");
  const seasonal = result?.schedules.find((s) => s.kind === "seasonal");
  const value = seasonal?.p_late_weighted ?? 0;
  return (
    <section className="overflow-hidden rounded-[36px] bg-brand p-7 text-white">
      <p className="text-[14px] font-medium text-white/90">
        Probabilidad de atraso con el cronograma estacional
      </p>
      <div className="mt-4 flex justify-center">
        <Gauge value={value} size={260} thickness={20} color="#fff" track="rgba(255,255,255,0.18)">
          <p className="tnum font-display text-[52px] font-bold leading-none tracking-[-0.03em]">
            {seasonal ? (
              <AnimatedNumber value={value * 100} format={(n) => `${Math.round(n)} %`} />
            ) : (
              "—"
            )}
          </p>
          <p className="mt-1 text-[13px] text-white/90">
            {fixed
              ? `Con cuota fija: ${formatPercent(fixed.p_late_weighted)}`
              : "Completa los datos y calcula"}
          </p>
        </Gauge>
      </div>
      <div className="mt-6 flex justify-between text-[12.5px] text-white/85">
        <span>0 %</span>
        <span>Ponderada por el escenario del ENFEN</span>
        <span>100 %</span>
      </div>
    </section>
  );
}
