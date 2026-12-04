import type { Schedule, SchedulesResponse } from "@/api/types";
import { AnimatedNumber } from "@/components/ui/AnimatedNumber";
import { Gauge } from "@/components/ui/Gauge";
import { formatPercent } from "@/lib/format";
import { paymentPressure } from "./risk";

type Comparison = {
  title: string;
  detail: string;
  value: (s: Schedule) => number | null;
};

// Las dos medidas del motor: el fijo suele ganar si el cliente ahorra, y el estacional si no
// ahorra. Se muestran juntas para no esconder ninguna (decisión del equipo del 04/12/2026).
const COMPARISONS: Comparison[] = [
  {
    title: "Si guarda lo que le sobra",
    detail: "Probabilidad de atraso: lo ahorrado en los meses buenos paga los flojos.",
    value: (s) => s.p_late_weighted,
  },
  {
    title: "Si no guarda nada",
    detail:
      "Presión de pago: alguna cuota no cabe en lo que entra ese mes y tendría que pedir prestado para pagarla.",
    value: (s) => paymentPressure(s)?.weighted ?? null,
  },
];

const percent = (value: number | null) => (value === null ? "—" : formatPercent(value));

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

      {fixed && seasonal && (
        <div className="mt-6 space-y-3">
          {COMPARISONS.map((c) => {
            const seasonalValue = c.value(seasonal);
            const fixedValue = c.value(fixed);
            return (
              <div key={c.title} className="rounded-[24px] bg-white/[0.12] p-4">
                <p className="text-[13.5px] font-semibold">{c.title}</p>
                <p className="mt-0.5 text-[12px] leading-snug text-white/85">{c.detail}</p>
                <dl className="tnum mt-3 grid grid-cols-2 gap-2 text-[12.5px]">
                  <div>
                    <dt className="text-white/80">Estacional</dt>
                    <dd className="font-display text-[22px] font-bold leading-tight">
                      {percent(seasonalValue)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-white/80">Cuota fija</dt>
                    <dd className="font-display text-[22px] font-bold leading-tight">
                      {percent(fixedValue)}
                    </dd>
                  </div>
                </dl>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
