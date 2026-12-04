import type { ScheduleRequest, SbsRating } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { StatusPill } from "@/components/ui/StatusPill";
import { formatMonthLong } from "@/lib/format";

const SBS_LABEL: Record<SbsRating, string> = {
  normal: "Normal",
  cpp: "CPP (con problemas potenciales)",
  deficient: "Deficiente",
  doubtful: "Dudoso",
  loss: "Pérdida",
};

/** Lo cualitativo que registró el asesor: centrales de riesgo y eventos esperados. */
export function RequestContext({ request }: { request: ScheduleRequest }) {
  const bureau = request.credit_bureau ?? null;
  const events = request.expected_events ?? [];
  if (!bureau && events.length === 0) return null;
  return (
    <Card className="p-5 sm:p-7">
      <h3 className="font-display text-[18px] font-bold tracking-[-0.01em]">
        Lo que registró el asesor
      </h3>
      {bureau && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-[14px]">
          <span className="text-muted">Centrales de riesgo:</span>
          <StatusPill tone={bureau.sbs_rating === "normal" ? "ok" : "warn"}>
            SBS {SBS_LABEL[bureau.sbs_rating]}
          </StatusPill>
          <StatusPill tone={bureau.has_overdue_debts ? "bad" : "neutral"}>
            {bureau.has_overdue_debts ? "Con deudas vencidas" : "Sin deudas vencidas"}
          </StatusPill>
        </div>
      )}
      {events.length > 0 && (
        <ul className="mt-4 space-y-2">
          {events.map((event) => (
            <li
              key={`${event.description}-${event.start_month}`}
              className="rounded-[20px] bg-sunken px-4 py-3 text-[13.5px]"
            >
              <span className="font-semibold">{event.description}</span>
              <span className="tnum block text-muted">
                Desde {formatMonthLong(event.start_month)}, {event.duration_months}{" "}
                {event.duration_months === 1 ? "mes" : "meses"} · ingreso{" "}
                {event.income_change_percent > 0 ? "+" : ""}
                {event.income_change_percent} %
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
