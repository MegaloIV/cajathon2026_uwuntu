import { ClipboardList, Gauge, TrafficCone, Wallet } from "lucide-react";
import { useMemo } from "react";
import { ApiError } from "@/api/client";
import { api } from "@/api/endpoints";
import type { EvaluationSummary, Scenario } from "@/api/types";
import { Notice } from "@/components/ui/Notice";
import { Reveal } from "@/components/ui/Reveal";
import type { ModuleId } from "@/components/shell/modules";
import { setEvaluationInUrl } from "@/features/history/evaluationUrl";
import { setRestructuringInUrl } from "@/features/restructuring/restructuringUrl";
import { useEnfen } from "@/features/enfen/useEnfen";
import { useApiResource } from "@/hooks/useApiResource";
import { formatPercent, formatSoles, MONTH_NAMES } from "@/lib/format";
import { monthKey, summarizeMonth } from "./advisorStats";
import { EnfenTile } from "./EnfenTile";
import { FollowUp } from "./FollowUp";
import { HomeHeader } from "./HomeHeader";
import { KpiTile } from "./KpiTile";
import { SCENARIO_ORDER } from "./labels";
import { RecentEvaluations } from "./RecentEvaluations";
import { ScenarioOdds } from "./ScenarioOdds";
import { WatchZones } from "./WatchZones";

type AdvisorHomeProps = { onNavigate: (id: ModuleId) => void };

/** Respuesta de un endpoint que necesita la base: `null` si respondió 503 (sin base). */
async function unlessUnavailable<T>(promise: Promise<T>): Promise<T | null> {
  try {
    return await promise;
  } catch (error) {
    if (error instanceof ApiError && error.status === 503) return null;
    throw error;
  }
}

const PAGE_SIZE = 100;
const MAX_PAGES = 5;

/** Evaluaciones del asesor (la API ya filtra las suyas), página a página hasta cubrir el mes. */
async function loadMyEvaluations(): Promise<EvaluationSummary[]> {
  const month = monthKey(new Date());
  const items: EvaluationSummary[] = [];
  let offset = 0;
  for (let page = 0; page < MAX_PAGES; page++) {
    const result = await api.evaluations({ limit: PAGE_SIZE, offset });
    items.push(...result.items);
    const last = result.items[result.items.length - 1];
    if (result.next_offset === null || !last || monthKey(last.created_at) < month) break;
    offset = result.next_offset;
  }
  return items;
}

const loadEvaluations = () => unlessUnavailable(loadMyEvaluations());
const loadRequests = () => unlessUnavailable(api.restructuringRequests(50));
const loadScenarios = () => api.scenarios();
const loadExposure = () => api.exposure();
const number = new Intl.NumberFormat("es-PE");

/** Inicio del asesor: sus evaluaciones, lo que tiene pendiente y el clima para la visita. */
export function AdvisorHome({ onNavigate }: AdvisorHomeProps) {
  const evaluations = useApiResource(loadEvaluations);
  const requests = useApiResource(loadRequests);
  const enfen = useEnfen();
  const scenarios = useApiResource(loadScenarios, enfen.version);
  const exposure = useApiResource(loadExposure);

  const month = monthKey(new Date());
  const monthName = MONTH_NAMES[Number(month.slice(5)) - 1];
  const items = useMemo(() => evaluations.data ?? [], [evaluations.data]);
  const summary = useMemo(() => summarizeMonth(items, month), [items, month]);
  const evaluationsUnavailable = !evaluations.loading && !evaluations.error && !evaluations.data;
  const requestsUnavailable = !requests.loading && !requests.error && !requests.data;

  const odds = useMemo(() => {
    const raw = scenarios.data?.probabilities;
    if (!raw) return null;
    return Object.fromEntries(
      SCENARIO_ORDER.filter((s) => s in raw).map((s) => [s, raw[s]]),
    ) as Partial<Record<Scenario, number>>;
  }, [scenarios.data]);

  const resources = [evaluations, requests, enfen, scenarios, exposure];
  const error = resources.find((r) => r.error)?.error ?? null;

  const openEvaluation = (id: string) => {
    onNavigate("history"); // limpia ?evaluation de la URL…
    setEvaluationInUrl(id); // …y aquí se pone la elegida, que el historial abre al montarse
  };

  const openRestructuring = (id: string) => {
    onNavigate("restructuring"); // limpia ?restructuring de la URL…
    setRestructuringInUrl(id); // …y aquí se pone la elegida, que la vista abre al montarse
  };

  const flagged = summary.red + summary.amber;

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
              onClick={() => resources.filter((r) => r.error).forEach((r) => r.reload())}
              className="font-semibold underline"
            >
              Reintentar
            </button>
          }
        >
          {error}
        </Notice>
      )}

      {evaluationsUnavailable && (
        <Notice>
          Tus evaluaciones no están disponibles en este momento (sin conexión con la base de datos).
          El clima y las zonas sí están al día.
        </Notice>
      )}

      {!evaluationsUnavailable && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Reveal index={1} className="h-full">
              <KpiTile
                icon={ClipboardList}
                label={`Evaluaciones de ${monthName}`}
                loading={evaluations.loading}
                value={number.format(summary.count)}
                detail={
                  summary.count === 0 ? "Aún no evalúas a nadie este mes" : "Hechas por ti este mes"
                }
              />
            </Reveal>
            <Reveal index={2} className="h-full">
              <KpiTile
                icon={Wallet}
                label="Monto evaluado del mes"
                loading={evaluations.loading}
                value={formatSoles(summary.amount)}
                detail={
                  summary.averageAmount !== null &&
                  `En promedio, ${formatSoles(summary.averageAmount)} por evaluación`
                }
              />
            </Reveal>
            <Reveal index={3} className="h-full">
              <KpiTile
                icon={Gauge}
                label="Probabilidad de atraso promedio"
                loading={evaluations.loading}
                value={summary.averageLate === null ? "—" : formatPercent(summary.averageLate)}
                detail="Del cronograma recomendado, en las evaluaciones del mes"
              />
            </Reveal>
            <Reveal index={4} className="h-full">
              <KpiTile
                icon={TrafficCone}
                label="Para revisar con cuidado"
                loading={evaluations.loading}
                value={
                  <>
                    {flagged}
                    <span className="ml-1.5 text-[16px] font-semibold text-muted">
                      de {summary.count}
                    </span>
                  </>
                }
                detail={`${summary.red} en rojo (atraso de 40 % o más) y ${summary.amber} en ámbar (15 % o más)`}
              />
            </Reveal>
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <Reveal index={5} className="h-full">
              <RecentEvaluations
                evaluations={items}
                loading={evaluations.loading}
                onOpen={openEvaluation}
                onSeeAll={() => onNavigate("history")}
                onEvaluate={() => onNavigate("evaluation")}
              />
            </Reveal>
            <Reveal index={6} className="h-full">
              <FollowUp
                evaluations={items}
                requests={requests.data?.requests ?? []}
                loading={evaluations.loading || requests.loading}
                requestsUnavailable={requestsUnavailable}
                onOpenEvaluation={openEvaluation}
                onOpenRestructuring={openRestructuring}
              />
            </Reveal>
          </div>
        </>
      )}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Reveal index={7} className="h-full">
          {/* Sin "Ver todas": el mapa de exposición es una vista de gerencia. */}
          <WatchZones zones={exposure.data?.features ?? []} loading={exposure.loading} />
        </Reveal>
        <Reveal index={8} className="flex h-full flex-col gap-5">
          <div>
            <EnfenTile enfen={enfen.data} loading={enfen.loading} />
          </div>
          <div className="flex-1">
            <ScenarioOdds probabilities={odds} status={enfen.data?.status ?? null} />
          </div>
        </Reveal>
      </div>
    </div>
  );
}
