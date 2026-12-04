import { useMemo, useState } from "react";
import { api } from "@/api/endpoints";
import type { ZoneExposure } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Reveal } from "@/components/ui/Reveal";
import { SelectField } from "@/components/ui/SelectField";
import { Stat } from "@/components/ui/Stat";
import { StatusPill } from "@/components/ui/StatusPill";
import { useApiResource } from "@/hooks/useApiResource";
import { cx } from "@/lib/cx";
import { formatPercent } from "@/lib/format";
import { ExposureMap } from "./ExposureMap";
import { RISK_COLOR, RISK_LABEL, RISK_TONE, SORT_OPTIONS, type SortKey } from "./labels";

const loadExposure = () => api.exposure();
const PAGE = 12;
const number = new Intl.NumberFormat("es-PE");

const SORTERS: Record<SortKey, (a: ZoneExposure, b: ZoneExposure) => number> = {
  exposure: (a, b) => b.properties.exposure - a.properties.exposure,
  portfolio: (a, b) => b.properties.pct_portfolio_exposed - a.properties.pct_portfolio_exposed,
  companies: (a, b) => b.properties.active_companies - a.properties.active_companies,
  name: (a, b) => a.properties.name.localeCompare(b.properties.name),
};

export function ExposureView() {
  const exposure = useApiResource(loadExposure);
  const [sort, setSort] = useState<SortKey>("exposure");
  const [selected, setSelected] = useState<string | null>(null);
  const [shown, setShown] = useState(PAGE);

  const zones = useMemo(() => exposure.data?.features ?? [], [exposure.data]);
  const sorted = useMemo(() => [...zones].sort(SORTERS[sort]), [zones, sort]);
  const highCount = zones.filter((z) => z.properties.risk_level === "high").length;
  const topShare = zones.reduce((max, z) => Math.max(max, z.properties.pct_portfolio_exposed), 0);
  const totalCompanies = zones.reduce((sum, z) => sum + z.properties.active_companies, 0);

  const select = (zone: string) => {
    setSelected(zone);
    const index = sorted.findIndex((z) => z.properties.zone === zone);
    if (index >= shown) setShown(index + 1);
  };

  return (
    <div className="space-y-5">
      {exposure.error && (
        <Notice
          tone="error"
          action={
            <button type="button" onClick={exposure.reload} className="font-semibold underline">
              Reintentar
            </button>
          }
        >
          {exposure.error}
        </Notice>
      )}

      <Reveal index={0}>
        <Card className="p-5 sm:p-7">
          <h2 className="font-display text-[22px] font-bold tracking-[-0.015em] sm:text-[24px]">
            Dónde está la exposición
          </h2>
          <p className="mt-1 max-w-[62ch] text-[14px] text-muted">
            Cada distrito cruza las empresas activas de la SUNAT con la amenaza del CENEPRED.
          </p>
          <div className="mt-5 grid grid-cols-1 gap-3 min-[480px]:grid-cols-3">
            <Stat
              label="Distritos con riesgo alto"
              value={`${highCount} de ${zones.length}`}
              warning={highCount > 0}
            />
            <Stat
              label="Mayor parte de la cartera"
              value={formatPercent(topShare, 1)}
              detail="En un solo distrito"
            />
            <Stat label="Empresas activas" value={number.format(totalCompanies)} detail="SUNAT" />
          </div>
        </Card>
      </Reveal>

      {exposure.loading && !exposure.data && (
        <Card>
          <p className="text-[14px] text-muted">Cargando los distritos…</p>
        </Card>
      )}

      {exposure.data && zones.length === 0 && (
        <Card>
          <p className="text-[14px] text-muted">
            Todavía no hay distritos con datos de exposición.
          </p>
        </Card>
      )}

      {zones.length > 0 && (
        <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
          <Reveal index={1} className="xl:sticky xl:top-6">
            <Card className="p-5 sm:p-6">
              <h3 className="font-display text-[19px] font-bold tracking-[-0.01em]">Mapa</h3>
              <p className="mb-4 mt-0.5 text-[13.5px] text-muted">
                La Libertad por distrito: toca uno para verlo en la lista.
              </p>
              <ExposureMap zones={zones} selected={selected} onSelect={select} />
            </Card>
          </Reveal>

          <Reveal index={2}>
            <Card className="p-5 sm:p-6">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h3 className="font-display text-[19px] font-bold tracking-[-0.01em]">
                    Distritos
                  </h3>
                  <p className="mt-0.5 text-[13.5px] text-muted">
                    La barra es la exposición: amenaza × empresas.
                  </p>
                </div>
                <div className="w-full sm:w-[240px]">
                  <SelectField
                    label="Ordenar por"
                    value={sort}
                    onChange={(value) => {
                      setSort(value as SortKey);
                      setShown(PAGE);
                    }}
                  >
                    {SORT_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </SelectField>
                </div>
              </div>

              <ul className="space-y-2.5">
                {sorted.slice(0, shown).map((zone) => {
                  const p = zone.properties;
                  return (
                    <li key={p.zone}>
                      <button
                        type="button"
                        onClick={() => setSelected(p.zone === selected ? null : p.zone)}
                        aria-pressed={selected === p.zone}
                        className={cx(
                          "block w-full rounded-[24px] bg-sunken p-4 text-left transition-shadow",
                          selected === p.zone && "ring-2 ring-brand",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="min-w-0 truncate text-[14.5px] font-semibold">
                            {p.name}
                          </span>
                          <StatusPill tone={RISK_TONE[p.risk_level]}>
                            {RISK_LABEL[p.risk_level]}
                          </StatusPill>
                        </div>
                        <div className="mt-3 flex items-center gap-3">
                          <div className="flex-1">
                            <ProgressBar
                              value={p.exposure}
                              height={8}
                              color={RISK_COLOR[p.risk_level]}
                            />
                          </div>
                          <span className="tnum w-12 text-right text-[13px] font-semibold">
                            {formatPercent(p.exposure)}
                          </span>
                        </div>
                        <dl className="tnum mt-3 grid grid-cols-2 gap-2 text-[12.5px]">
                          <div>
                            <dt className="text-muted">Empresas activas</dt>
                            <dd className="font-semibold">{number.format(p.active_companies)}</dd>
                          </div>
                          <div>
                            <dt className="text-muted">Cartera expuesta</dt>
                            <dd className="font-semibold">
                              {formatPercent(p.pct_portfolio_exposed, 1)}
                            </dd>
                          </div>
                        </dl>
                      </button>
                    </li>
                  );
                })}
              </ul>
              {shown < sorted.length && (
                <button
                  type="button"
                  onClick={() => setShown((n) => n + PAGE)}
                  className="pressable mx-auto mt-4 block rounded-full bg-sunken px-6 py-2.5 text-[13.5px] font-semibold hover:bg-sep"
                >
                  Ver más ({sorted.length - shown})
                </button>
              )}
            </Card>
          </Reveal>
        </div>
      )}
    </div>
  );
}
