import { ArrowRight, CalendarClock, CloudRain, MapPin, Radar, ShieldAlert } from "lucide-react";
import { useMemo } from "react";
import { api } from "@/api/endpoints";
import type { Scenario } from "@/api/types";
import { Notice } from "@/components/ui/Notice";
import { Reveal } from "@/components/ui/Reveal";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { useApiResource } from "@/hooks/useApiResource";
import { formatDateLong, formatPercent } from "@/lib/format";
import type { ModuleId } from "@/components/shell/modules";
import { ExposedByMonth } from "./ExposedByMonth";
import { KpiTile } from "./KpiTile";
import { ENFEN_LABEL, MAGNITUDE_LABEL, SCENARIO_LABEL, SCENARIO_ORDER } from "./labels";
import { PortfolioLate } from "./PortfolioLate";
import { ScenarioOdds } from "./ScenarioOdds";
import { WatchZones } from "./WatchZones";

type HomeViewProps = { onNavigate: (id: ModuleId) => void };

const loadEnfen = () => api.enfenStatus();
const loadScenarios = () => api.scenarios();
const loadExposure = () => api.exposure();
const loadPlanning = () => api.planningZones();
const number = new Intl.NumberFormat("es-PE");

function weekday(date: Date) {
  const day = date.toLocaleDateString("es-PE", { weekday: "long" });
  return day[0].toUpperCase() + day.slice(1);
}

function greeting(date: Date) {
  const hour = date.getHours();
  return hour < 12 ? "Buenos días" : hour < 19 ? "Buenas tardes" : "Buenas noches";
}

function Planning() {
  const planning = useApiResource(loadPlanning);
  return (
    <ExposedByMonth
      rows={planning.data?.rows ?? []}
      loading={planning.loading}
      error={planning.error}
    />
  );
}

export function HomeView({ onNavigate }: HomeViewProps) {
  const { user } = useAuth();
  const manager = isManager(user?.role);
  const enfen = useApiResource(loadEnfen);
  const scenarios = useApiResource(loadScenarios);
  const exposure = useApiResource(loadExposure);
  const today = new Date();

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
  const magnitude = enfen.data?.expected_magnitude;
  const error = enfen.error ?? scenarios.error ?? exposure.error;
  const firstName = user?.name.split(" ")[0];

  return (
    <div className="space-y-5">
      <Reveal index={0}>
        <div className="flex flex-col gap-5 px-1 pt-1 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="text-[14px] font-medium text-muted">
              {weekday(today)}, {formatDateLong(today)}
            </p>
            <h1 className="mt-1 font-display text-[30px] font-bold leading-tight tracking-[-0.025em] sm:text-[36px]">
              {greeting(today)}
              {firstName ? `, ${firstName}` : ""}
            </h1>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              onClick={() => onNavigate("restructuring")}
              className="pressable inline-flex h-12 items-center gap-2 rounded-full bg-white px-5 text-[14.5px] font-semibold shadow-[0_1px_2px_rgba(60,20,10,0.05)] hover:bg-surface-alt"
            >
              <CalendarClock size={17} className="text-muted" />
              Reprogramar
            </button>
            <button
              type="button"
              onClick={() => onNavigate("evaluation")}
              className="pressable group inline-flex h-12 items-center gap-3 rounded-full bg-brand pl-5 pr-1.5 text-[14.5px] font-semibold text-white hover:bg-brand-hover"
            >
              Evaluar a un cliente
              <span className="grid h-9 w-9 place-items-center rounded-full bg-white text-brand transition-transform duration-300 ease-[cubic-bezier(0.23,1,0.32,1)] group-hover:translate-x-0.5">
                <ArrowRight size={17} />
              </span>
            </button>
          </div>
        </div>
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
          <KpiTile
            icon={Radar}
            label="Aviso ENFEN"
            accent={status === "alert"}
            loading={enfen.loading}
            value={status ? ENFEN_LABEL[status] : "—"}
            detail={
              enfen.data && (
                <>
                  {magnitude ? `Magnitud ${MAGNITUDE_LABEL[magnitude]} · ` : ""}
                  comunicado del{" "}
                  {new Date(`${enfen.data.issued_on}T00:00:00`).toLocaleDateString("es-PE", {
                    day: "numeric",
                    month: "long",
                  })}
                </>
              )
            }
          />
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
            onSeeAll={manager ? () => onNavigate("exposure") : undefined}
          />
        </Reveal>
        <Reveal index={6} className="h-full">
          <ScenarioOdds probabilities={odds} status={status} />
        </Reveal>
      </div>

      {manager && (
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
      )}
    </div>
  );
}
