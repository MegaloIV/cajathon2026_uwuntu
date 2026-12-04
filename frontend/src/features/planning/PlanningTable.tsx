import type { PlanningRow } from "@/api/types";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { StatusPill } from "@/components/ui/StatusPill";
import { formatMonthLong, formatPercent, formatSoles } from "@/lib/format";
import { RISK_BAR, RISK_LABEL, RISK_TONE, riskLevel, suggestedTarget } from "./labels";

type PlanningTableProps = {
  rows: PlanningRow[];
  zoneName: (id: string) => string;
  manualBase: number;
  onSelect: (zone: string, month: string) => void;
};

function TargetCell({ row }: { row: PlanningRow }) {
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">{formatPercent(row.lending_target_factor)}</span>
        {row.campaign && <StatusPill tone="brand">{row.campaign}</StatusPill>}
      </div>
      {row.target_reason && <p className="text-[12px] text-muted">{row.target_reason}</p>}
    </div>
  );
}

const solesOrDash = (amount: number | null) => (amount === null ? "—" : formatSoles(amount));

export function PlanningTable({ rows, zoneName, manualBase, onSelect }: PlanningTableProps) {
  return (
    <>
      <div className="hidden overflow-x-auto rounded-[24px] bg-sunken md:block">
        <table className="tnum w-full min-w-[920px] text-left text-[13.5px]">
          <thead>
            <tr className="text-[12px] text-muted">
              {[
                "Zona",
                "Mes",
                "Riesgo",
                "Cartera expuesta",
                "Meta de colocación",
                "Meta en soles",
                "Cobranza",
              ].map((header) => (
                <th key={header} className="px-4 pb-2 pt-4 font-semibold">
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const level = riskLevel(row.risk);
              return (
                <tr key={`${row.zone}-${row.month}`} className="border-t border-sep">
                  <td className="px-4 py-2.5 font-semibold">{zoneName(row.zone)}</td>
                  <td className="px-4 py-2.5 first-letter:uppercase">
                    {formatMonthLong(row.month)}
                  </td>
                  <td className="w-[190px] px-4 py-2.5">
                    <div className="flex items-center gap-3">
                      <div className="w-20">
                        <ProgressBar value={row.risk} color={RISK_BAR[level]} height={8} />
                      </div>
                      <span className="font-semibold">{formatPercent(row.risk)}</span>
                    </div>
                  </td>
                  <td className="px-4 py-2.5">{formatSoles(row.exposed_portfolio)}</td>
                  <td className="max-w-[240px] px-4 py-2.5">
                    <TargetCell row={row} />
                  </td>
                  <td className="px-4 py-2.5 font-semibold">
                    {solesOrDash(suggestedTarget(row, manualBase))}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="block">{formatPercent(row.collection_weight)}</span>
                    <button
                      type="button"
                      onClick={() => onSelect(row.zone, row.month)}
                      className="text-[12px] font-semibold text-brand-ink underline"
                    >
                      Ver cobranza
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <ul className="space-y-2.5 md:hidden">
        {rows.map((row) => {
          const level = riskLevel(row.risk);
          return (
            <li key={`${row.zone}-${row.month}`} className="rounded-[24px] bg-sunken p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-[14px] font-semibold">{zoneName(row.zone)}</p>
                  <p className="text-[12.5px] first-letter:uppercase text-muted">
                    {formatMonthLong(row.month)}
                  </p>
                </div>
                <StatusPill tone={RISK_TONE[level]}>{RISK_LABEL[level]}</StatusPill>
              </div>
              <div className="mt-3 flex items-center gap-3">
                <div className="flex-1">
                  <ProgressBar value={row.risk} color={RISK_BAR[level]} height={8} />
                </div>
                <span className="tnum text-[13px] font-semibold">{formatPercent(row.risk)}</span>
              </div>
              {row.campaign && (
                <div className="mt-3">
                  <StatusPill tone="brand">{row.campaign}</StatusPill>
                </div>
              )}
              <dl className="tnum mt-3 space-y-1 text-[12.5px]">
                {[
                  ["Cartera expuesta", formatSoles(row.exposed_portfolio)],
                  ["Meta", formatPercent(row.lending_target_factor)],
                  ["Meta en soles", solesOrDash(suggestedTarget(row, manualBase))],
                  ["Cobranza", formatPercent(row.collection_weight)],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-3">
                    <dt className="text-muted">{label}</dt>
                    <dd className="text-right font-semibold">{value}</dd>
                  </div>
                ))}
              </dl>
              {row.target_reason && (
                <p className="mt-2 text-[12px] text-muted">{row.target_reason}</p>
              )}
              <button
                type="button"
                onClick={() => onSelect(row.zone, row.month)}
                className="pressable mt-3 rounded-full bg-white/70 px-4 py-2 text-[12.5px] font-semibold hover:bg-sep"
              >
                Ver cobranza prioritaria
              </button>
            </li>
          );
        })}
      </ul>
    </>
  );
}
