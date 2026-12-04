import { useCallback, useMemo, useState } from "react";
import { api } from "@/api/endpoints";
import type { EvaluationSummary } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { Reveal } from "@/components/ui/Reveal";
import { SelectField } from "@/components/ui/SelectField";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { useCatalogs } from "@/features/evaluation/useCatalogs";
import { useApiResource } from "@/hooks/useApiResource";
import { advisorLabel } from "@/lib/advisor";
import { cx } from "@/lib/cx";
import { errorMessage } from "@/lib/errorMessage";
import { EvaluationRow } from "./EvaluationRow";
import { Spinner } from "@/components/ui/Spinner";

const PAGE = 20;

/** `advisor`: id del asesor; solo lo usa el gerente ("" = todos). */
export type HistoryFilters = { zone: string; businessType: string; advisor: string };

type EvaluationListProps = {
  filters: HistoryFilters;
  onFiltersChange: (filters: HistoryFilters) => void;
  onOpen: (id: string) => void;
};

type MorePages = { key: string; items: EvaluationSummary[]; next: number | null };

export function EvaluationList({ filters, onFiltersChange, onOpen }: EvaluationListProps) {
  const { user } = useAuth();
  const manager = isManager(user?.role);
  const catalogs = useCatalogs();
  const { zone, businessType } = filters;
  const advisor = manager ? filters.advisor : "";
  const load = useCallback(
    () =>
      api.evaluations({
        limit: PAGE,
        zone_id: zone,
        business_type_id: businessType,
        advisor_id: advisor,
      }),
    [zone, businessType, advisor],
  );
  const first = useApiResource(load);
  // Solo el gerente filtra por asesor: los que tienen evaluaciones a su vista.
  const loadAdvisors = useCallback(
    () => (manager ? api.evaluationAdvisors() : Promise.resolve(null)),
    [manager],
  );
  const advisors = useApiResource(loadAdvisors);

  // Las páginas que se cargan con "Ver más", válidas solo para los filtros con que se pidieron.
  const key = `${zone}|${businessType}|${advisor}`;
  const [more, setMore] = useState<MorePages | null>(null);
  const [moreBusy, setMoreBusy] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);
  const extra = more?.key === key ? more : null;
  const items = useMemo(
    () => [...(first.data?.items ?? []), ...(extra?.items ?? [])],
    [first.data, extra],
  );
  const next = extra ? extra.next : (first.data?.next_offset ?? null);

  const loadMore = async () => {
    if (next === null) return;
    setMoreBusy(true);
    setMoreError(null);
    try {
      const page = await api.evaluations({
        limit: PAGE,
        offset: next,
        zone_id: zone,
        business_type_id: businessType,
        advisor_id: advisor,
      });
      setMore({ key, items: [...(extra?.items ?? []), ...page.items], next: page.next_offset });
    } catch (e) {
      setMoreError(errorMessage(e));
    } finally {
      setMoreBusy(false);
    }
  };

  const reload = () => {
    setMore(null);
    first.reload();
  };

  // El gerente regional solo ve las zonas de su región en el filtro.
  const region = user?.region ?? null;
  const zones = useMemo(
    () =>
      catalogs.zones
        .filter((z) => !region || z.region === region)
        .sort((a, b) => a.name.localeCompare(b.name)),
    [catalogs.zones, region],
  );
  const businessTypes = useMemo(
    () => [...catalogs.businessTypes].sort((a, b) => a.name.localeCompare(b.name)),
    [catalogs.businessTypes],
  );
  const filtered = Boolean(zone || businessType || advisor);

  return (
    <div className="space-y-5">
      <Reveal index={0}>
        <Card className="p-5 sm:p-7">
          <h2 className="font-display text-[22px] font-bold tracking-[-0.015em] sm:text-[24px]">
            {manager ? "Evaluaciones" : "Mis evaluaciones"}
          </h2>
          <p className="mt-1 max-w-[62ch] text-[14px] text-muted">
            {manager
              ? "Las evaluaciones guardadas de los asesores, de la más reciente a la más antigua. Ábrelas para ver los cronogramas y seguir el plan B."
              : "Tus evaluaciones guardadas, de la más reciente a la más antigua. Ábrelas para ver los cronogramas y seguir el plan B con el cliente."}
          </p>
          <div
            className={cx(
              "mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2",
              manager && "lg:grid-cols-3",
            )}
          >
            <SelectField
              label="Zona"
              value={zone}
              onChange={(value) => onFiltersChange({ ...filters, zone: value })}
              disabled={catalogs.loading}
            >
              <option value="">Todas</option>
              {zones.map((z) => (
                <option key={z.id} value={z.id}>
                  {z.name}
                </option>
              ))}
            </SelectField>
            <SelectField
              label="Actividad del cliente"
              value={businessType}
              onChange={(value) => onFiltersChange({ ...filters, businessType: value })}
              disabled={catalogs.loading}
            >
              <option value="">Todas</option>
              {businessTypes.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </SelectField>
            {manager && (
              <SelectField
                label="Asesor"
                value={advisor}
                onChange={(value) => onFiltersChange({ ...filters, advisor: value })}
                disabled={advisors.loading || Boolean(advisors.error)}
                hint={advisors.error ? "No se pudo cargar la lista de asesores." : undefined}
              >
                <option value="">Todos</option>
                {advisors.data?.advisors.map((a) => (
                  <option key={a.id} value={a.id}>
                    {`${advisorLabel(a.name, a.id)}${a.agency ? ` · ${a.agency}` : ""} (${a.evaluations})`}
                  </option>
                ))}
              </SelectField>
            )}
          </div>
        </Card>
      </Reveal>

      {first.error && (
        <Notice
          tone="error"
          action={
            <button type="button" onClick={reload} className="font-semibold underline">
              Reintentar
            </button>
          }
        >
          {first.error}
        </Notice>
      )}

      <Reveal index={1}>
        <Card className="p-4 sm:p-5">
          {first.loading ? (
            <p className="px-2 py-6 text-center text-[14px] text-muted">Cargando evaluaciones…</p>
          ) : items.length === 0 && !first.error ? (
            <p className="px-2 py-6 text-center text-[14px] text-muted">
              {filtered
                ? "No hay evaluaciones con estos filtros."
                : manager
                  ? "Todavía no hay evaluaciones guardadas."
                  : "Todavía no tienes evaluaciones guardadas. Las que calcules en Evaluar aparecerán aquí."}
            </p>
          ) : (
            <ul className="space-y-2">
              {items.map((e) => (
                <EvaluationRow key={e.id} evaluation={e} showAdvisor={manager} onOpen={onOpen} />
              ))}
            </ul>
          )}
          {moreError && (
            <div className="mt-3">
              <Notice tone="error">{moreError}</Notice>
            </div>
          )}
          {next !== null && !first.loading && (
            <button
              type="button"
              onClick={() => void loadMore()}
              disabled={moreBusy}
              className="pressable mx-auto mt-4 flex items-center gap-2 rounded-full bg-sunken px-6 py-3 text-[14px] font-semibold hover:bg-sunken/70 disabled:opacity-60"
            >
              {moreBusy ? (
                <>
                  <Spinner /> Cargando…
                </>
              ) : (
                "Ver más"
              )}
            </button>
          )}
        </Card>
      </Reveal>
    </div>
  );
}
