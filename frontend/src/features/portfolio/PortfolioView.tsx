import { useCallback, useMemo, useState } from "react";
import { api } from "@/api/endpoints";
import type { Scenario } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { Reveal } from "@/components/ui/Reveal";
import { Segmented } from "@/components/ui/Segmented";
import { SelectField } from "@/components/ui/SelectField";
import { useApiResource } from "@/hooks/useApiResource";
import { SCENARIO_OPTIONS } from "./labels";
import { ScheduleResultCard } from "./ScheduleResultCard";

const loadZones = () => api.zones();

type SimulationProps = { scenario: Scenario; zone: string };

function Simulation({ scenario, zone }: SimulationProps) {
  const load = useCallback(
    () => api.portfolioSimulation({ scenario, zones: zone ? [zone] : null }),
    [scenario, zone],
  );
  const simulation = useApiResource(load);

  if (simulation.error)
    return (
      <Notice
        tone="error"
        action={
          <button type="button" onClick={simulation.reload} className="font-semibold underline">
            Reintentar
          </button>
        }
      >
        {simulation.error}
      </Notice>
    );
  if (!simulation.data)
    return (
      <Card>
        <p className="text-[14px] text-muted">Simulando la cartera con los tres cronogramas…</p>
      </Card>
    );

  const { results, n_clients: clients, notices } = simulation.data;
  const fixed = results.find((r) => r.kind === "fixed");
  const lowest = Math.min(...results.map((r) => r.pct_late));
  const bestKinds = results.filter((r) => r.pct_late === lowest).map((r) => r.kind);
  return (
    <>
      <p className="px-1 text-[13.5px] text-muted">
        {clients} {clients === 1 ? "cliente" : "clientes"} en la simulación.
      </p>
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
        {results.map((result, i) => (
          <Reveal key={result.kind} index={i} className="h-full">
            <ScheduleResultCard
              result={result}
              fixed={fixed}
              best={bestKinds.length === 1 && bestKinds[0] === result.kind}
            />
          </Reveal>
        ))}
      </div>
      {notices.length > 0 && (
        <div className="space-y-2">
          {notices.map((notice) => (
            <Notice key={notice}>{notice}</Notice>
          ))}
        </div>
      )}
    </>
  );
}

export function PortfolioView() {
  const zones = useApiResource(loadZones);
  const [scenario, setScenario] = useState<Scenario>("strong_nino");
  const [zone, setZone] = useState("");
  const sortedZones = useMemo(
    () => [...(zones.data ?? [])].sort((a, b) => a.name.localeCompare(b.name)),
    [zones.data],
  );
  const detail = SCENARIO_OPTIONS.find((o) => o.value === scenario)?.detail;

  return (
    <div className="space-y-5">
      <Reveal index={0}>
        <Card className="p-5 sm:p-7">
          <h2 className="font-display text-[22px] font-bold tracking-[-0.015em] sm:text-[24px]">
            La cartera bajo un escenario
          </h2>
          <p className="mt-1 max-w-[62ch] text-[14px] text-muted">
            Prueba la cartera con la cuota fija, la estacional y la estacional con plan B.
          </p>
          <div className="mt-5 grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
            <div>
              <span className="mb-1.5 hidden text-[13px] font-semibold md:block">Escenario</span>
              <Segmented
                className="hidden md:flex"
                label="Escenario"
                value={scenario}
                onChange={setScenario}
                options={SCENARIO_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
              />
              <div className="md:hidden">
                <SelectField
                  label="Escenario"
                  value={scenario}
                  onChange={(value) => setScenario(value as Scenario)}
                >
                  {SCENARIO_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </SelectField>
              </div>
              <p className="mt-1.5 px-2 text-[12.5px] text-muted">{detail}</p>
            </div>
            <SelectField
              label="Zona"
              value={zone}
              onChange={setZone}
              disabled={zones.loading}
              hint={zones.error ?? undefined}
            >
              <option value="">Toda la cartera</option>
              {sortedZones.map((z) => (
                <option key={z.id} value={z.id}>
                  {z.name}
                </option>
              ))}
            </SelectField>
          </div>
        </Card>
      </Reveal>
      <Simulation key={`${scenario}|${zone}`} scenario={scenario} zone={zone} />
    </div>
  );
}
