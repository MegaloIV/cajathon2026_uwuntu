import type { Installment } from "@/api/types";
import { formatMonthLong, formatSolesCents } from "@/lib/format";

type InstallmentTableProps = { installments: Installment[]; graceMonths?: string[] };

export function InstallmentTable({ installments, graceMonths = [] }: InstallmentTableProps) {
  return (
    <div className="mt-5 overflow-x-auto rounded-[24px] bg-sunken">
      <table className="tnum w-full sm:min-w-[480px] text-left text-[13.5px]">
        <thead>
          <tr className="text-[12px] text-muted">
            {["N.°", "Mes", "Cuota", ""].map((header) => (
              <th key={header} className="px-4 pb-2 pt-4 font-semibold">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {installments.map((installment, index) => (
            <tr key={installment.month} className="border-t border-sep">
              <td className="px-4 py-2.5 text-muted">{index + 1}</td>
              <td className="px-4 py-2.5 first-letter:uppercase">
                {formatMonthLong(installment.month)}
              </td>
              <td className="px-4 py-2.5 font-semibold">{formatSolesCents(installment.amount)}</td>
              <td className="px-4 py-2.5">
                {graceMonths.includes(installment.month) && !installment.interest_only && (
                  <span className="rounded-full bg-white px-2.5 py-1 text-[11.5px] font-semibold text-muted">
                    Gracia
                  </span>
                )}
                {installment.interest_only && (
                  <span className="rounded-full bg-white px-2.5 py-1 text-[11.5px] font-semibold text-muted">
                    Solo intereses
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
