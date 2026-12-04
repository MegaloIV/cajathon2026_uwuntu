import { CalendarClock, ChevronRight, ShieldCheck, type LucideIcon } from "lucide-react";
import type { EvaluationSummary } from "@/api/types";
import { Card } from "@/components/ui/Card";
import type { Tone } from "@/components/ui/StatusPill";
import { PLAN_B_STATUS } from "@/features/evaluation/labels";
import { OPTION_TEXT, REQUEST_STATUS } from "@/features/restructuring/labels";
import type { RestructuringSummary } from "@/features/restructuring/types";
import { formatSoles } from "@/lib/format";
import { RowPill } from "./RowPill";
import { PENDING_PLAN_B, PLAN_B_NEXT } from "./advisorStats";

type FollowUpProps = {
  evaluations: EvaluationSummary[];
  requests: RestructuringSummary[];
  loading: boolean;
  /** Las reprogramaciones no se pudieron leer (sin base de datos). */
  requestsUnavailable: boolean;
  onOpenEvaluation: (id: string) => void;
  /** Abre esa solicitud de reprogramación (su seguimiento), no solo la lista. */
  onOpenRestructuring: (id: string) => void;
};

const SHOWN = 6;

const PENDING_REQUEST = new Set<RestructuringSummary["status"]>([
  "requested",
  "offered",
  "accepted",
]);

const REQUEST_NEXT: Partial<Record<RestructuringSummary["status"], string>> = {
  requested: "Falta enviarle la simulación",
  offered: "Falta la respuesta del cliente",
  accepted: "El cliente aceptó: falta confirmarla",
};

type Item = {
  key: string;
  icon: LucideIcon;
  title: string;
  next: string;
  pill: { label: string; tone: Tone };
  onOpen: () => void;
};

/** Lo que espera algo del asesor: planes B por cerrar y reprogramaciones en curso. */
export function FollowUp({
  evaluations,
  requests,
  loading,
  requestsUnavailable,
  onOpenEvaluation,
  onOpenRestructuring,
}: FollowUpProps) {
  const items: Item[] = [
    ...evaluations
      .filter((e) => PENDING_PLAN_B.has(e.plan_b_status))
      .map((e) => ({
        key: `plan-b-${e.id}`,
        icon: ShieldCheck,
        title: `Plan B · ${e.business_type_name} · ${e.zone_name}`,
        next: PLAN_B_NEXT[e.plan_b_status] ?? "",
        pill: PLAN_B_STATUS[e.plan_b_status],
        onOpen: () => onOpenEvaluation(e.id),
      })),
    ...requests
      .filter((r) => PENDING_REQUEST.has(r.status))
      .map((r) => ({
        key: `request-${r.id}`,
        icon: CalendarClock,
        title: `${OPTION_TEXT[r.kind].title} · cuota de ${formatSoles(r.regular_installment)}`,
        next: REQUEST_NEXT[r.status] ?? "",
        pill: REQUEST_STATUS[r.status],
        onOpen: () => onOpenRestructuring(r.id),
      })),
  ];
  const shown = items.slice(0, SHOWN);

  return (
    <Card className="flex h-full flex-col p-5 sm:p-7">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-[20px] font-bold tracking-[-0.015em]">
            Seguimiento pendiente
          </h2>
          <p className="mt-0.5 text-[13.5px] text-muted">
            Nada se aplica sin el cliente: esto espera su respuesta o tu confirmación.
          </p>
        </div>
        {!loading && items.length > 0 && (
          <span className="tnum grid h-9 min-w-9 shrink-0 place-items-center rounded-full bg-brand-soft px-2.5 text-[14px] font-bold text-brand-ink">
            {items.length}
          </span>
        )}
      </div>

      {loading ? (
        <ul className="mt-5 space-y-2" aria-hidden>
          {Array.from({ length: 3 }, (_, i) => (
            <li key={i} className="rounded-[20px] bg-sunken px-4 py-3.5">
              <span className="block h-4 w-40 animate-pulse rounded-full bg-white/70" />
              <span className="mt-2 block h-3 w-32 animate-pulse rounded-full bg-white/70" />
            </li>
          ))}
        </ul>
      ) : shown.length === 0 ? (
        <p className="mt-5 rounded-[20px] bg-sunken px-4 py-6 text-center text-[13.5px] text-muted">
          Todo al día: no tienes planes B ni reprogramaciones por cerrar.
        </p>
      ) : (
        <ul className="mt-5 space-y-2">
          {shown.map(({ key, icon: Icon, title, next, pill, onOpen }) => (
            <li key={key}>
              <button
                type="button"
                onClick={onOpen}
                className="pressable flex w-full items-center gap-3 rounded-[20px] bg-sunken px-4 py-3 text-left hover:bg-sunken/70"
              >
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white text-muted">
                  <Icon size={16} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14px] font-semibold">{title}</span>
                  <span className="mt-0.5 block text-[12.5px] text-muted">{next}</span>
                  <span className="mt-1.5 block">
                    <RowPill tone={pill.tone}>{pill.label}</RowPill>
                  </span>
                </span>
                <ChevronRight size={18} className="shrink-0 text-muted" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {!loading && items.length > shown.length && (
        <p className="mt-3 text-[12.5px] text-muted">Y {items.length - shown.length} más.</p>
      )}
      {requestsUnavailable && (
        <p className="mt-3 text-[12.5px] text-muted">
          Las reprogramaciones no están disponibles en este momento.
        </p>
      )}
    </Card>
  );
}
