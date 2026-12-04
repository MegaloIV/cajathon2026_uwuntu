import { ArrowUpRight } from "lucide-react";
import type { ZoneExposure } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { StatusPill } from "@/components/ui/StatusPill";
import { formatPercent } from "@/lib/format";
import { RISK_COLOR, RISK_LABEL, RISK_TONE } from "./labels";

type WatchZonesProps = {
  zones: ZoneExposure[];
  loading: boolean;
  onSeeAll?: () => void;
};

const SHOWN = 6;

export function WatchZones({ zones, loading, onSeeAll }: WatchZonesProps) {
  const top = [...zones]
    .sort((a, b) => b.properties.pct_portfolio_exposed - a.properties.pct_portfolio_exposed)
    .slice(0, SHOWN);
  const max = top[0]?.properties.pct_portfolio_exposed || 1;
  return (
    <Card className="h-full p-5 sm:p-7">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-[20px] font-bold tracking-[-0.015em]">
            Zonas a vigilar
          </h2>
          <p className="mt-0.5 text-[13.5px] text-muted">
            Donde se concentra la cartera expuesta al clima. Sirve para diseñar el crédito, nunca
            para negarlo.
          </p>
        </div>
        {onSeeAll && (
          <button
            type="button"
            onClick={onSeeAll}
            className="pressable inline-flex shrink-0 items-center gap-1 rounded-full bg-sunken px-3.5 py-2 text-[12.5px] font-semibold text-ink hover:bg-[#efeceb]"
          >
            Ver todas
            <ArrowUpRight size={14} />
          </button>
        )}
      </div>

      <ul className="mt-5 divide-y divide-sep">
        {loading &&
          Array.from({ length: 4 }, (_, i) => (
            <li key={i} className="py-3.5" aria-hidden>
              <span className="block h-4 w-40 animate-pulse rounded-full bg-sunken" />
              <span className="mt-2.5 block h-2 w-full animate-pulse rounded-full bg-sunken" />
            </li>
          ))}
        {!loading && top.length === 0 && (
          <li className="py-6 text-center text-[13.5px] text-muted">Sin datos de exposición.</li>
        )}
        {top.map((zone, i) => {
          const p = zone.properties;
          return (
            <li key={p.zone} className="py-3.5 first:pt-0 last:pb-0">
              <div className="flex items-center gap-3">
                <span className="tnum w-5 text-[13px] font-semibold text-faint">{i + 1}</span>
                <p className="min-w-0 flex-1 truncate text-[14.5px] font-semibold">{p.name}</p>
                <span className="tnum hidden text-[12.5px] text-muted sm:inline">
                  {formatPercent(p.pct_portfolio_exposed, 1)} de la cartera
                </span>
                <StatusPill tone={RISK_TONE[p.risk_level]}>{RISK_LABEL[p.risk_level]}</StatusPill>
              </div>
              <div className="mt-2 pl-8">
                <ProgressBar
                  value={p.pct_portfolio_exposed / max}
                  color={RISK_COLOR[p.risk_level]}
                  height={6}
                  delay={0.05 * i}
                />
              </div>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
