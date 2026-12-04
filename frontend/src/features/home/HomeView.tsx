import { CloudRain, MapPin, ShieldAlert } from "lucide-react";
import { useMemo } from "react";
import { api } from "@/api/endpoints";
import type { Scenario } from "@/api/types";
import { Notice } from "@/components/ui/Notice";
import { Reveal } from "@/components/ui/Reveal";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { useEnfen } from "@/features/enfen/useEnfen";
import { useApiResource } from "@/hooks/useApiResource";
import { formatPercent } from "@/lib/format";
import type { ModuleId } from "@/components/shell/modules";
import { AdvisorHome } from "./AdvisorHome";
import { EnfenTile } from "./EnfenTile";
import { ExposedByMonth } from "./ExposedByMonth";
import { HomeHeader } from "./HomeHeader";
import { KpiTile } from "./KpiTile";
import { SCENARIO_LABEL, SCENARIO_ORDER } from "./labels";
import { PortfolioLate } from "./PortfolioLate";
import { ScenarioOdds } from "./ScenarioOdds";
import { WatchZones } from "./WatchZones";

type HomeViewProps = { onNavigate: (id: ModuleId) => void };

const loadScenarios = () => api.scenarios();
const loadExposure = () => api.exposure();
const loadPlanning = () => api.planningZones();
const number = new Intl.NumberFormat("es-PE");

function Planning() {
  // La planificación usa el estado ENFEN vigente: se vuelve a pedir si el gerente lo cambia.
  const planning = useApiResource(loadPlanning, useEnfen().version);
  return (
    <ExposedByMonth
      rows={planning.data?.rows ?? []}
      loading={planning.loading}
      error={planning.error}
    />
  );
}

/** Inicio: el gerente ve la región y la cartera; el asesor, solo lo suyo (AdvisorHome). */
export function HomeView({ onNavigate }: HomeViewProps) {
  const { user } = useAuth();
  return isManager(user?.role) ? (
    <ManagerHome onNavigate={onNavigate} />
  ) : (
    <AdvisorHome onNavigate={onNavigate} />
  );
}

function ManagerHome({ onNavigate }: HomeViewProps) {
  const enfen = useEnfen();
  const scenarios = useApiResource(loadScenarios, enfen.version);
  const exposure = useApiResource(loadExposure);

  const odds = useMemo(() => {
    const raw = scenarios.data?.probabilities;
    if (!raw) return null;
    return Object.fromEntries(
      SCENARIO_ORDER.filter((s) => s in raw).map((s) => [s, raw[s]]),
    ) as Partial<Record<Scenario, number>>;
  }, [scenarios.data]);

  const likely = useMemo<Scenario | null>(() => {
    if (!odds) return null;
    return SCENARIO_ORDER.reduce<Scenario>(
      (best, s) => ((odds[s] ?? 0) > (odds[best] ?? 0) ? s : best),
      "normal",
    );
  }, [odds]);

  const impact = odds ? 1 - (odds.normal ?? 0) : null;
  const worstClimate = odds
    ? SCENARIO_ORDER.filter((s) => s !== "normal").reduce<Scenario>(
        (best, s) => ((odds[s] ?? 0) > (odds[best] ?? 0) ? s : best),
        "heavy_rains",
      )
    : null;

  const zones = useMemo(() => exposure.data?.features ?? [], [exposure.data]);
  const highZones = zones.filter((z) => z.properties.risk_level === "high");
  const highCompanies = highZones.reduce((sum, z) => sum + z.properties.active_companies, 0);
  const highShare = highZones.reduce((sum, z) => sum + z.properties.pct_portfolio_exposed, 0);

  const status = enfen.data?.status ?? null;
  const error = enfen.error ?? scenarios.error ?? exposure.error;

  return (
    <div className="space-y-5">
      <Reveal index={0}>
        <HomeHeader onNavigate={onNavigate} />
      </Reveal>

      {error && (
        <Notice
          tone="error"
          action={
            <button
              type="button"
              onClick={() => {
                enfen.reload();
                scenarios.reload();
                exposure.reload();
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

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Reveal index={1} className="h-full">
          <EnfenTile enfen={enfen.data} loading={enfen.loading} />
        </Reveal>
        <Reveal index={2} className="h-full">
          <KpiTile
            icon={CloudRain}
            label="Año con impacto del clima"
            loading={scenarios.loading}
            value={impact == null ? "—" : formatPercent(impact)}
            detail={
              worstClimate &&
              odds &&
              `Lo más probable dentro de eso: ${SCENARIO_LABEL[worstClimate].toLowerCase()} (${formatPercent(odds[worstClimate] ?? 0)})`
            }
          />
        </Reveal>
        <Reveal index={3} className="h-full">
          <KpiTile
            icon={ShieldAlert}
            label="Zonas en riesgo alto"
            loading={exposure.loading}
            value={
              <>
                {highZones.length}
                <span className="ml-1.5 text-[16px] font-semibold text-muted">
                  de {zones.length}
                </span>
              </>
            }
            detail={`${number.format(highCompanies)} empresas activas en ellas`}
          />
        </Reveal>
        <Reveal index={4} className="h-full">
          <KpiTile
            icon={MapPin}
            label="Cartera expuesta en riesgo alto"
            loading={exposure.loading}
            value={formatPercent(Math.min(1, highShare), 1)}
            detail="Parte del monto de la cartera, según la exposición de cada zona"
          />
        </Reveal>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Reveal index={5} className="h-full">
          <WatchZones
            zones={zones}
            loading={exposure.loading}
            onSeeAll={() => onNavigate("exposure")}
          />
        </Reveal>
        <Reveal index={6} className="h-full">
          <ScenarioOdds probabilities={odds} status={status} />
        </Reveal>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Reveal index={7} className="h-full">
          <Planning />
        </Reveal>
        <Reveal index={8} className="h-full">
          {likely ? (
            <PortfolioLate scenario={likely} />
          ) : (
            <div className="panel h-full animate-pulse rounded-[28px]" aria-hidden />
          )}
        </Reveal>
      </div>
    </div>
  );
}
