import { Copy } from "lucide-react";
import { useCallback } from "react";
import { api } from "@/api/endpoints";
import type { CollectionLoan } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { StatusPill } from "@/components/ui/StatusPill";
import { useToast } from "@/components/toast/useToast";
import { useEnfen } from "@/features/enfen/useEnfen";
import { useApiResource } from "@/hooks/useApiResource";
import { formatMonthLong, formatPercent, formatSoles } from "@/lib/format";
import { ACTION_LABEL, ACTION_TONE, RISK_LABEL, RISK_TONE, riskLevel } from "./labels";

type CollectionPanelProps = {
  zone: string;
  month: string;
  zoneName: (id: string) => string;
  businessTypeName: (id: string) => string;
};

// Presión de pago: qué parte del excedente esperado del mes se lleva la cuota.
const pressureText = (loan: CollectionLoan) =>
  loan.payment_pressure >= 10 ? "Sin excedente" : formatPercent(loan.payment_pressure);

// Referencia corta del crédito y botón para copiar su id completo (para buscarlo en el sistema).
function LoanRef({ loan }: { loan: CollectionLoan }) {
  const { notify } = useToast();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(loan.loan_id);
      notify({ title: "Id del crédito copiado", detail: loan.loan_id, tone: "info" });
    } catch {
      notify({ title: "No se pudo copiar el id del crédito", tone: "alert" });
    }
  };
  return (
    <span className="inline-flex items-center gap-1.5">
      <span title={loan.loan_id}>{loan.loan_ref}</span>
      <button
        type="button"
        onClick={() => void copy()}
        title="Copiar el id completo"
        aria-label={`Copiar el id completo del crédito ${loan.loan_ref}`}
        className="pressable rounded-full p-1 text-muted hover:text-ink"
      >
        <Copy size={14} />
      </button>
    </span>
  );
}

export function CollectionPanel({ zone, month, zoneName, businessTypeName }: CollectionPanelProps) {
  const load = useCallback(() => api.planningCollection(zone, month), [zone, month]);
  const collection = useApiResource(load, useEnfen().version);
  const data = collection.data;

  return (
    <Card className="p-5 sm:p-7">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-display text-[19px] font-bold tracking-[-0.01em]">
            Cobranza prioritaria
          </h3>
          <p className="mt-0.5 text-[13.5px] first-letter:uppercase text-muted">
            {zoneName(zone)} · {formatMonthLong(month)}. Primero los créditos cuya cuota tiene más
            riesgo de no alcanzar.
          </p>
        </div>
        {data && (
          <StatusPill tone={RISK_TONE[riskLevel(data.zone_risk)]}>
            {RISK_LABEL[riskLevel(data.zone_risk)]} · {formatPercent(data.zone_risk)}
          </StatusPill>
        )}
      </div>

      {collection.error && (
        <div className="mt-4">
          <Notice
            tone="error"
            action={
              <button type="button" onClick={collection.reload} className="font-semibold underline">
                Reintentar
              </button>
            }
          >
            {collection.error}
          </Notice>
        </div>
      )}

      {collection.loading && !data && (
        <p className="mt-4 text-[14px] text-muted">Revisando los créditos de la zona…</p>
      )}

      {data && (
        <>
          <p className="tnum mt-4 text-[13.5px]">
            <span className="font-semibold">
              {data.n_loans} {data.n_loans === 1 ? "crédito" : "créditos"}
            </span>{" "}
            con cuota en el mes · saldo {formatSoles(data.total_balance)}
            {data.loans.length < data.n_loans && (
              <span className="text-muted"> · se muestran los {data.loans.length} primeros</span>
            )}
          </p>

          {data.loans.length === 0 ? (
            <p className="mt-3 text-[14px] text-muted">
              No hay créditos de la cartera con cuota en este mes.
            </p>
          ) : (
            <>
              <div className="mt-4 hidden overflow-x-auto rounded-[24px] bg-sunken md:block">
                <table className="tnum w-full min-w-[860px] text-left text-[13.5px]">
                  <thead>
                    <tr className="text-[12px] text-muted">
                      {[
                        "Crédito",
                        "Giro",
                        "Saldo",
                        "Cuota",
                        "Prob. de que la cuota no alcance",
                        "Cuota / excedente",
                        "Acción sugerida",
                      ].map((header) => (
                        <th key={header} className="px-4 pb-2 pt-4 font-semibold">
                          {header}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.loans.map((loan) => (
                      <tr key={loan.loan_id} className="border-t border-sep align-top">
                        <td className="whitespace-nowrap px-4 py-2.5 font-semibold">
                          <LoanRef loan={loan} />
                        </td>
                        <td className="px-4 py-2.5">{businessTypeName(loan.business_type)}</td>
                        <td className="px-4 py-2.5">{formatSoles(loan.balance)}</td>
                        <td className="px-4 py-2.5">{formatSoles(loan.installment)}</td>
                        <td className="px-4 py-2.5">{formatPercent(loan.p_shortfall)}</td>
                        <td className="px-4 py-2.5">{pressureText(loan)}</td>
                        <td className="max-w-[280px] px-4 py-2.5">
                          <StatusPill tone={ACTION_TONE[loan.action]}>
                            {ACTION_LABEL[loan.action]}
                          </StatusPill>
                          <p className="mt-1 text-[12px] text-muted">{loan.reason}</p>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <ul className="mt-4 space-y-2.5 md:hidden">
                {data.loans.map((loan) => (
                  <li key={loan.loan_id} className="rounded-[24px] bg-sunken p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-[14px] font-semibold">
                          <LoanRef loan={loan} />
                        </p>
                        <p className="truncate text-[12.5px] text-muted">
                          {businessTypeName(loan.business_type)}
                        </p>
                      </div>
                      <StatusPill tone={ACTION_TONE[loan.action]}>
                        {ACTION_LABEL[loan.action]}
                      </StatusPill>
                    </div>
                    <dl className="tnum mt-3 space-y-1 text-[12.5px]">
                      {[
                        ["Saldo", formatSoles(loan.balance)],
                        ["Cuota", formatSoles(loan.installment)],
                        ["Prob. de que no alcance", formatPercent(loan.p_shortfall)],
                        ["Cuota / excedente", pressureText(loan)],
                      ].map(([label, value]) => (
                        <div key={label} className="flex justify-between gap-3">
                          <dt className="text-muted">{label}</dt>
                          <dd className="text-right font-semibold">{value}</dd>
                        </div>
                      ))}
                    </dl>
                    <p className="mt-2 text-[12px] text-muted">{loan.reason}</p>
                  </li>
                ))}
              </ul>
            </>
          )}

          {data.notices.length > 0 && (
            <div className="mt-4 space-y-2">
              {data.notices.map((notice) => (
                <Notice key={notice}>{notice}</Notice>
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  );
}
