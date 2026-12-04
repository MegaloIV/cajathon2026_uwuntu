import { FileCheck2 } from "lucide-react";
import { InstallmentTable } from "@/components/InstallmentTable";
import { PrintArea } from "@/components/PrintArea";
import { ShareActions } from "@/components/ShareActions";
import { formatMonthLong, formatSoles } from "@/lib/format";
import { contractText } from "./clientText";
import type { RestructuringContract } from "./types";

export function ContractCard({ contract }: { contract: RestructuringContract }) {
  const printId = `contrato-${contract.contract_number}`;
  const graceMonths = contract.grace_period?.months ?? [];
  return (
    <div className="mt-5">
      <PrintArea id={printId} title={`Contrato nuevo ${contract.contract_number}`}>
        <div className="rounded-[28px] bg-white p-5">
          <p className="inline-flex items-center gap-2 text-[14px] font-semibold">
            <FileCheck2 size={17} className="text-ok" /> Contrato nuevo{" "}
            <span className="tnum">{contract.contract_number}</span>
          </p>
          <div className="mt-4 grid gap-3 sm:grid-cols-4">
            {[
              ["Monto", formatSoles(contract.amount)],
              ["Cuota", formatSoles(contract.regular_installment)],
              ["Plazo", `${contract.term_months} meses`],
              ["TEA", `${(contract.annual_rate * 100).toFixed(2)} %`],
            ].map(([label, value]) => (
              <div key={label} className="rounded-[20px] bg-sunken p-4">
                <p className="text-[12.5px] text-muted">{label}</p>
                <p className="tnum mt-0.5 font-display text-[20px] font-bold">{value}</p>
              </div>
            ))}
          </div>
          <p className="mt-3 px-1 text-[13px] text-muted">
            De {formatMonthLong(contract.first_month)} a {formatMonthLong(contract.last_month)} ·
            paga en total {formatSoles(contract.client_total_cost)}
            {contract.grace_period
              ? ` · ${graceMonths.length} mes(es) de gracia ${contract.grace_period.kind === "partial" ? "solo de intereses" : "total"}`
              : ""}
          </p>
          <p className="mt-3 rounded-[20px] bg-sunken px-4 py-3 text-[13px] leading-relaxed">
            {contract.text}
          </p>
          <InstallmentTable installments={contract.installments} graceMonths={graceMonths} />
        </div>
      </PrintArea>
      <ShareActions
        className="mt-4"
        title={`Contrato nuevo ${contract.contract_number}`}
        text={contractText(contract)}
        printTarget={printId}
      />
    </div>
  );
}
