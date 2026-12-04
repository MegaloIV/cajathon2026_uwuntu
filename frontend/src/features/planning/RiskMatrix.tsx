import { cx } from "@/lib/cx";
import { formatMonth, formatMonthLong, formatPercent } from "@/lib/format";
import { RISK_CELL, riskLevel } from "./labels";

export type MatrixCell = { risk: number; campaign: string | null; reason: string };

export type MatrixRow = { zone: string; name: string; cells: Map<string, MatrixCell> };

type RiskMatrixProps = {
  months: string[];
  rows: MatrixRow[];
  rainZones: Set<string>;
  onSelect: (zone: string, month: string) => void;
};

export function RiskMatrix({ months, rows, rainZones, onSelect }: RiskMatrixProps) {
  return (
    <div>
      <p className="mb-2 text-[12px] text-muted md:hidden">Desliza para ver todos los meses.</p>
      <div className="max-h-[520px] overflow-auto rounded-[24px] bg-sunken">
        <table className="tnum border-separate border-spacing-[3px] text-[12.5px]">
          <thead>
            <tr className="text-[11.5px] text-muted">
              <th className="sticky left-0 top-0 z-20 min-w-[128px] bg-sunken px-3 py-2 text-left font-semibold">
                Zona
              </th>
              {months.map((month) => (
                <th
                  key={month}
                  title={formatMonthLong(month)}
                  className="sticky top-0 z-10 min-w-[46px] whitespace-nowrap bg-sunken px-1 py-2 font-semibold"
                >
                  {formatMonth(month)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.zone}>
                <th
                  scope="row"
                  className="sticky left-0 z-10 bg-sunken px-3 py-1 text-left text-[13px] font-semibold"
                >
                  <span className="block max-w-[150px] truncate">
                    {row.name}
                    {rainZones.has(row.zone) && (
                      <span className="ml-1.5 text-[11px] font-medium text-[color:var(--scenario-rains)]">
                        · lluvia
                      </span>
                    )}
                  </span>
                </th>
                {months.map((month) => {
                  const cell = row.cells.get(month);
                  if (cell === undefined) return <td key={month} />;
                  const level = riskLevel(cell.risk);
                  const title = [
                    row.name,
                    formatMonthLong(month),
                    formatPercent(cell.risk),
                    cell.campaign,
                    cell.reason,
                  ]
                    .filter(Boolean)
                    .join(" · ");
                  return (
                    <td
                      key={month}
                      className={cx(
                        "rounded-[10px] p-0 text-center font-semibold",
                        RISK_CELL[level],
                        cell.campaign && "ring-2 ring-inset ring-brand",
                      )}
                    >
                      <button
                        type="button"
                        title={title}
                        aria-label={`${title}. Ver cobranza prioritaria`}
                        onClick={() => onSelect(row.zone, month)}
                        className="w-full px-1 py-1.5"
                      >
                        {Math.round(cell.risk * 100)}
                        {cell.campaign && "*"}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
        {(["high", "medium", "low"] as const).map((level) => (
          <span key={level} className="inline-flex items-center gap-1.5">
            <span className={cx("h-3 w-3 rounded-[4px]", RISK_CELL[level])} />
            {level === "high" ? "60 % o más" : level === "medium" ? "30 a 59 %" : "Menos de 30 %"}
          </span>
        ))}
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-[4px] ring-2 ring-inset ring-brand" />* Mes de campaña
          comercial en la zona
        </span>
        <span>
          Cada celda es la probabilidad de impacto climático (%). Tócala para ver la cobranza
          prioritaria.
        </span>
      </div>
    </div>
  );
}
