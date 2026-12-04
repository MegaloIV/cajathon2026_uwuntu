import { useCallback, useMemo, useState } from "react";
import { api } from "@/api/endpoints";
import { Card } from "@/components/ui/Card";
import { FillDemoButton } from "@/components/ui/FillDemoButton";
import { MoneyField } from "@/components/ui/MoneyField";
import { Notice } from "@/components/ui/Notice";
import { Reveal } from "@/components/ui/Reveal";
import { Segmented } from "@/components/ui/Segmented";
import { SelectField } from "@/components/ui/SelectField";
import { Stat } from "@/components/ui/Stat";
import { useEnfen } from "@/features/enfen/useEnfen";
import { useApiResource } from "@/hooks/useApiResource";
import { randomLendingBase } from "@/lib/demoData";
import { addMonths, formatMonthLong, formatSoles, toMonth } from "@/lib/format";
import { CollectionPanel } from "./CollectionPanel";
import { riskLevel, suggestedTarget } from "./labels";
import { PlanningTable } from "./PlanningTable";
import { RiskMatrix, type MatrixRow } from "./RiskMatrix";

const loadZones = () => api.zones();
const loadBusinessTypes = () => api.businessTypes();
const PAGE = 12;
const HORIZONS = ["6", "12", "24"] as const;
type Horizon = (typeof HORIZONS)[number];
const CURRENT_MONTH = toMonth(new Date());
// Mes de inicio: desde 3 meses atrás hasta 12 meses adelante.
const START_OPTIONS = Array.from({ length: 16 }, (_, i) => addMonths(CURRENT_MONTH, i - 3));

export function PlanningView() {
  const [start, setStart] = useState(CURRENT_MONTH);
  const [horizon, setHorizon] = useState<Horizon>("12");
  const loadPlanning = useCallback(
    () => api.planningZones({ start, months: Number(horizon) }),
    [start, horizon],
  );
  // Depende del estado ENFEN vigente: se vuelve a pedir si el gerente lo cambia.
  const planning = useApiResource(loadPlanning, useEnfen().version);
  const zones = useApiResource(loadZones);
  const businessTypes = useApiResource(loadBusinessTypes);
  const [province, setProvince] = useState("");
  const [zone, setZone] = useState("");
  const [month, setMonth] = useState("");
  const [shown, setShown] = useState(PAGE);
  const [manualBase, setManualBase] = useState(0);

  const typeNames = useMemo(
    () => new Map((businessTypes.data ?? []).map((t) => [t.id, t.name])),
    [businessTypes.data],
  );
  const businessTypeName = useCallback((id: string) => typeNames.get(id) ?? id, [typeNames]);

  const zoneInfo = useMemo(() => new Map((zones.data ?? []).map((z) => [z.id, z])), [zones.data]);
  const zoneName = useCallback((id: string) => zoneInfo.get(id)?.name ?? id, [zoneInfo]);
  const allRows = useMemo(() => planning.data?.rows ?? [], [planning.data]);

  const provinces = useMemo(
    () =>
      [...new Set((zones.data ?? []).map((z) => z.province))].sort((a, b) => a.localeCompare(b)),
    [zones.data],
  );
  const months = useMemo(() => [...new Set(allRows.map((r) => r.month))].sort(), [allRows]);
  const zoneOptions = useMemo(
    () =>
      [...new Set(allRows.map((r) => r.zone))]
        .filter((id) => !province || zoneInfo.get(id)?.province === province)
        .sort((a, b) => zoneName(a).localeCompare(zoneName(b))),
    [allRows, province, zoneInfo, zoneName],
  );

  const rows = useMemo(
    () =>
      allRows.filter(
        (r) =>
          (!province || zoneInfo.get(r.zone)?.province === province) &&
          (!zone || r.zone === zone) &&
          (!month || r.month === month),
      ),
    [allRows, province, zone, month, zoneInfo],
  );

  const rain = useMemo(() => planning.data?.rain_confirmations ?? {}, [planning.data]);
  const rainZones = useMemo(
    () => new Set(Object.keys(rain).filter((id) => rain[id].confirmed)),
    [rain],
  );

  const summary = useMemo(() => {
    const highZones = new Set<string>();
    const highMonths = new Set<string>();
    const byMonth = new Map<string, number>();
    for (const row of rows) {
      if (riskLevel(row.risk) === "high") {
        highZones.add(row.zone);
        highMonths.add(row.month);
      }
      byMonth.set(row.month, (byMonth.get(row.month) ?? 0) + row.exposed_portfolio);
    }
    let peakMonth = "";
    let peak = 0;
    for (const [m, total] of byMonth) if (total > peak) [peakMonth, peak] = [m, total];
    let target = 0;
    let withTarget = 0;
    for (const row of rows) {
      const value = suggestedTarget(row, manualBase);
      if (value === null) continue;
      target += value;
      withTarget += 1;
    }
    return {
      highZones: highZones.size,
      highMonths: highMonths.size,
      peak,
      peakMonth,
      campaigns: rows.filter((r) => r.campaign).length,
      target,
      withTarget,
    };
  }, [rows, manualBase]);

  const missingBase = useMemo(() => allRows.some((r) => r.base_lending_target == null), [allRows]);

  const matrix = useMemo(() => {
    const byZone = new Map<string, MatrixRow>();
    for (const row of rows) {
      const entry = byZone.get(row.zone) ?? {
        zone: row.zone,
        name: zoneName(row.zone),
        cells: new Map(),
      };
      entry.cells.set(row.month, {
        risk: row.risk,
        campaign: row.campaign ?? null,
        reason: row.target_reason,
      });
      byZone.set(row.zone, entry);
    }
    const peak = (r: MatrixRow) => Math.max(...[...r.cells.values()].map((c) => c.risk));
    return [...byZone.values()].sort((a, b) => peak(b) - peak(a) || a.name.localeCompare(b.name));
  }, [rows, zoneName]);

  const sorted = useMemo(
    () => [...rows].sort((a, b) => b.risk - a.risk || b.exposed_portfolio - a.exposed_portfolio),
    [rows],
  );
  const matrixMonths = month ? [month] : months;
  const confirmedNames = [...rainZones].map(zoneName);

  const changeProvince = (value: string) => {
    setProvince(value);
    setZone("");
    setShown(PAGE);
  };
  const change = (set: (value: string) => void) => (value: string) => {
    set(value);
    setShown(PAGE);
  };
  const changePeriod = (apply: () => void) => {
    apply();
    setMonth("");
    setShown(PAGE);
  };
  const selectCell = (zoneId: string, monthId: string) => {
    setProvince("");
    setZone(zoneId);
    setMonth(monthId);
    setShown(PAGE);
    requestAnimationFrame(() =>
      document
        .getElementById("planning-collection")
        ?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
  };

  const error = planning.error ?? zones.error ?? businessTypes.error;
  return (
    <div className="space-y-5">
      {error && (
        <Notice
          tone="error"
          action={
            <button
              type="button"
              onClick={() => {
                planning.reload();
                zones.reload();
                businessTypes.reload();
              }}
              className="font-semibold underline"
            >
              Reintentar
            </button>
          }
        >
          {error}
        </Notice>
      )}

      <Reveal index={0}>
        <Card className="p-5 sm:p-7">
          <div className="flex items-start justify-between gap-3">
            <h2 className="min-w-0 font-display text-[22px] font-bold tracking-[-0.015em] sm:text-[24px]">
              Riesgo por zona y mes
            </h2>
            {/* Solo llena la meta base: los filtros no son datos que se ingresan. */}
            {missingBase && <FillDemoButton onFill={() => setManualBase(randomLendingBase())} />}
          </div>
          <p className="mt-1 max-w-[62ch] text-[14px] text-muted">
            Dónde y cuándo el clima puede pegar a la cartera, y cómo ajustar las metas y la
            cobranza. En campañas comerciales (Navidad, Fiestas Patrias, Día de la Madre, campaña
            escolar) la meta se sostiene, salvo lluvias muy fuertes.
          </p>
          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <SelectField
              label="Desde"
              value={start}
              onChange={(value) => changePeriod(() => setStart(value))}
            >
              {START_OPTIONS.map((m) => (
                <option key={m} value={m}>
                  {formatMonthLong(m)}
                </option>
              ))}
            </SelectField>
            <div>
              <span className="mb-1.5 block text-[13px] font-semibold">Horizonte</span>
              <Segmented
                label="Horizonte"
                value={horizon}
                onChange={(value) => changePeriod(() => setHorizon(value))}
                options={HORIZONS.map((h) => ({ value: h, label: `${h} meses` }))}
              />
            </div>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <SelectField
              label="Provincia"
              value={province}
              onChange={changeProvince}
              disabled={zones.loading}
            >
              <option value="">Todas</option>
              {provinces.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </SelectField>
            <SelectField
              label="Zona"
              value={zone}
              onChange={change(setZone)}
              disabled={planning.loading || zones.loading}
            >
              <option value="">Todas</option>
              {zoneOptions.map((id) => (
                <option key={id} value={id}>
                  {zoneName(id)}
                </option>
              ))}
            </SelectField>
            <SelectField
              label="Mes"
              value={month}
              onChange={change(setMonth)}
              disabled={planning.loading}
            >
              <option value="">Todos</option>
              {months.map((m) => (
                <option key={m} value={m}>
                  {formatMonthLong(m)}
                </option>
              ))}
            </SelectField>
          </div>
          {missingBase && (
            <div className="mt-4 max-w-[420px]">
              <MoneyField
                label="Meta base mensual de colocación"
                value={manualBase}
                onChange={setManualBase}
                hint="Para las zonas sin colocación registrada en la cartera: la meta en soles es esta base × la meta sugerida."
              />
            </div>
          )}
        </Card>
      </Reveal>

      {planning.loading && !planning.data && (
        <Card>
          <p className="text-[14px] text-muted">Calculando el riesgo de cada zona…</p>
        </Card>
      )}

      {planning.data && (
        <>
          <Reveal index={1}>
            <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 lg:grid-cols-3">
              <Stat
                label="Zonas con algún mes de riesgo alto"
                value={String(summary.highZones)}
                detail={`de ${matrix.length} en la vista, por la lluvia de cada mes`}
                warning={summary.highZones > 0}
              />
              <Stat
                label="Meses con riesgo alto"
                value={String(summary.highMonths)}
                detail={`de ${matrixMonths.length} en la vista`}
                warning={summary.highMonths > 0}
              />
              <Stat
                label={month ? "Cartera expuesta" : "Cartera expuesta en el pico"}
                value={formatSoles(summary.peak)}
                detail={
                  summary.peakMonth && !month
                    ? formatMonthLong(summary.peakMonth)
                    : "Suma de las zonas"
                }
              />
              <Stat
                label="Lluvia confirmada"
                value={`${rainZones.size} ${rainZones.size === 1 ? "zona" : "zonas"}`}
                detail="Con lluvia sobre el umbral"
                warning={rainZones.size > 0}
              />
              <Stat
                label="Meta sugerida en soles"
                value={summary.withTarget > 0 ? formatSoles(summary.target) : "—"}
                detail={
                  summary.withTarget > 0
                    ? `Suma de ${summary.withTarget} zona-mes con meta base`
                    : "Ingresa una meta base mensual"
                }
              />
              <Stat
                label="Meses de campaña"
                value={String(summary.campaigns)}
                detail="Zona-mes donde la meta se sostiene"
              />
            </div>
          </Reveal>

          {rainZones.size > 0 && (
            <Reveal index={2}>
              <Notice>
                Impacto confirmado por lluvia en {confirmedNames.join(", ")}. Contacta primero a sus
                clientes.
              </Notice>
            </Reveal>
          )}

          <Reveal index={2}>
            <Card className="p-5 sm:p-7">
              <h3 className="font-display text-[19px] font-bold tracking-[-0.01em]">
                Mapa de calor
              </h3>
              <p className="mb-4 mt-0.5 text-[13.5px] text-muted">
                Las zonas con más riesgo van arriba. Los meses en rojo son los críticos.
              </p>
              {matrix.length > 0 ? (
                <RiskMatrix
                  months={matrixMonths}
                  rows={matrix}
                  rainZones={rainZones}
                  onSelect={selectCell}
                />
              ) : (
                <p className="text-[14px] text-muted">No hay zonas con estos filtros.</p>
              )}
            </Card>
          </Reveal>

          <Reveal index={3}>
            <div id="planning-collection" className="scroll-mt-24">
              {zone && month ? (
                <CollectionPanel
                  zone={zone}
                  month={month}
                  zoneName={zoneName}
                  businessTypeName={businessTypeName}
                />
              ) : (
                <Card className="p-5 sm:p-7">
                  <h3 className="font-display text-[19px] font-bold tracking-[-0.01em]">
                    Cobranza prioritaria
                  </h3>
                  <p className="mt-0.5 text-[13.5px] text-muted">
                    Elige una zona y un mes (o toca una celda del mapa de calor) para ver qué
                    créditos atender primero.
                  </p>
                </Card>
              )}
            </div>
          </Reveal>

          <Reveal index={4}>
            <Card className="p-5 sm:p-7">
              <h3 className="font-display text-[19px] font-bold tracking-[-0.01em]">Detalle</h3>
              <p className="mb-4 mt-0.5 text-[13.5px] text-muted">
                Meta de colocación: 100 % es la meta normal; la razón explica el ajuste. Cobranza:
                parte del esfuerzo del asesor.
              </p>
              {sorted.length > 0 ? (
                <>
                  <PlanningTable
                    rows={sorted.slice(0, shown)}
                    zoneName={zoneName}
                    manualBase={manualBase}
                    onSelect={selectCell}
                  />
                  {shown < sorted.length && (
                    <button
                      type="button"
                      onClick={() => setShown((n) => n + PAGE)}
                      className="pressable mx-auto mt-4 block rounded-full bg-sunken px-6 py-2.5 text-[13.5px] font-semibold hover:bg-sep"
                    >
                      Ver más ({sorted.length - shown})
                    </button>
                  )}
                </>
              ) : (
                <p className="text-[14px] text-muted">No hay datos con estos filtros.</p>
              )}
            </Card>
          </Reveal>

          {planning.data.notices.length > 0 && (
            <div className="space-y-2">
              {planning.data.notices.map((notice) => (
                <Notice key={notice}>{notice}</Notice>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
