import { useCallback } from "react";
import { api } from "@/api/endpoints";
import type { Scenario } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { useApiResource } from "@/hooks/useApiResource";
import { cx } from "@/lib/cx";
import { SCENARIO_LABEL, SCHEDULE_LABEL } from "./labels";

type PortfolioLateProps = { scenario: Scenario };

const percent = (fraction: number) => `${(fraction * 100).toFixed(1).replace(".", ",")} %`;

/** Atraso esperado de la cartera con cada cronograma, en el escenario más probable. */
export function PortfolioLate({ scenario }: PortfolioLateProps) {
  const load = useCallback(() => api.portfolioSimulation({ scenario, zones: null }), [scenario]);
  const simulation = useApiResource(load);
  const results = simulation.data?.results ?? [];
  const fixed = results.find((r) => r.kind === "fixed");
  const best = results.reduce<(typeof results)[number] | undefined>(
    (low, r) => (!low || r.pct_late < low.pct_late ? r : low),
    undefined,
  );
  const max = Math.max(0.05, ...results.map((r) => r.pct_late));
  const saved = fixed && best ? fixed.pct_late - best.pct_late : 0;

  return (
    <Card className="flex h-full flex-col p-5 sm:p-7">
      <h2 className="font-display text-[20px] font-bold tracking-[-0.015em]">
        Atraso esperado de la cartera
      </h2>
      <p className="mt-0.5 text-[13.5px] text-muted">
        Simulación con el escenario más probable: {SCENARIO_LABEL[scenario].toLowerCase()}.
      </p>

      {simulation.error && (
        <div className="mt-5">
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
        </div>
      )}

      {!simulation.error && (
        <>
          <p className="tnum mt-5 font-display text-[40px] font-bold leading-none tracking-[-0.03em]">
            {simulation.loading || !best ? (
              <span className="block h-10 w-32 animate-pulse rounded-full bg-sunken" aria-hidden />
            ) : saved > 0.0005 ? (
              <>
                −{(saved * 100).toFixed(1).replace(".", ",")}
                <span className="ml-1 text-[18px] font-semibold text-muted">puntos de atraso</span>
              </>
            ) : (
              percent(best.pct_late)
            )}
          </p>
          {!simulation.loading && best && saved > 0.0005 && (
            <p className="mt-1.5 text-[13px] text-muted">
              Con {SCHEDULE_LABEL[best.kind].toLowerCase()} frente a la cuota fija, en{" "}
              {simulation.data?.n_clients ?? 0} clientes.
            </p>
          )}
          <ul className="mt-5 space-y-3.5">
            {(simulation.loading ? [] : results).map((r, i) => (
              <li key={r.kind}>
                <div className="mb-1.5 flex items-baseline justify-between text-[13.5px]">
                  <span className={cx("font-semibold", r === best && "text-brand-ink")}>
                    {SCHEDULE_LABEL[r.kind]}
                  </span>
                  <span className="tnum font-semibold">{percent(r.pct_late)}</span>
                </div>
                <ProgressBar
                  value={r.pct_late / max}
                  color={r === best ? "var(--brand)" : "var(--sep-strong)"}
                  height={8}
                  delay={0.06 * i}
                />
              </li>
            ))}
            {simulation.loading &&
              Array.from({ length: 3 }, (_, i) => (
                <li key={i} aria-hidden>
                  <span className="block h-3.5 w-28 animate-pulse rounded-full bg-sunken" />
                  <span className="mt-2 block h-2 w-full animate-pulse rounded-full bg-sunken" />
                </li>
              ))}
          </ul>
        </>
      )}
    </Card>
  );
}
