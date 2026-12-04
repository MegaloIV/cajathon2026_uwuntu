import type { EnfenStatus, Scenario } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { formatPercent } from "@/lib/format";
import { ENFEN_DETAIL, SCENARIO_COLOR, SCENARIO_LABEL, SCENARIO_ORDER } from "./labels";

type ScenarioOddsProps = {
  probabilities: Partial<Record<Scenario, number>> | null;
  status: EnfenStatus["status"] | null;
};

export function ScenarioOdds({ probabilities, status }: ScenarioOddsProps) {
  return (
    <Card className="flex h-full flex-col p-5 sm:p-7">
      <h2 className="font-display text-[20px] font-bold tracking-[-0.015em]">Cómo viene el año</h2>
      <p className="mt-0.5 text-[13.5px] text-muted">
        Probabilidad de cada escenario con el aviso ENFEN vigente.
      </p>
      <ul className="mt-5 space-y-4">
        {SCENARIO_ORDER.map((scenario, i) => {
          const value = probabilities?.[scenario];
          return (
            <li key={scenario}>
              <div className="mb-1.5 flex items-baseline justify-between gap-2 text-[13.5px]">
                <span className="flex items-center gap-2 font-semibold">
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ background: SCENARIO_COLOR[scenario] }}
                  />
                  {SCENARIO_LABEL[scenario]}
                </span>
                <span className="tnum font-semibold">
                  {value == null ? "—" : formatPercent(value)}
                </span>
              </div>
              <ProgressBar
                value={value ?? 0}
                color={SCENARIO_COLOR[scenario]}
                height={8}
                delay={0.06 * i}
              />
            </li>
          );
        })}
      </ul>
      <div className="min-h-6 flex-1" />
      {status && (
        <p className="rounded-[20px] bg-sunken px-4 py-3 text-[13px] leading-snug text-muted">
          {ENFEN_DETAIL[status]}
        </p>
      )}
    </Card>
  );
}
