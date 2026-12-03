import { ArrowRight, Calculator } from "lucide-react";
import { useMemo, useState } from "react";
import { api } from "@/api/endpoints";
import type { RestructuringOption } from "@/api/types";
import { InstallmentBars } from "@/components/InstallmentBars";
import { InstallmentTable } from "@/components/InstallmentTable";
import { Card } from "@/components/ui/Card";
import { MoneyField } from "@/components/ui/MoneyField";
import { Notice } from "@/components/ui/Notice";
import { NumberField } from "@/components/ui/NumberField";
import { PrimaryButton } from "@/components/ui/PrimaryButton";
import { Reveal } from "@/components/ui/Reveal";
import { Segmented } from "@/components/ui/Segmented";
import { SelectField } from "@/components/ui/SelectField";
import { cx } from "@/lib/cx";
import { errorMessage } from "@/lib/errorMessage";
import { addMonths, formatMonth, formatMonthLong, formatSoles, toMonth } from "@/lib/format";
import { OptionCard } from "./OptionCard";

type GraceMonths = "0" | "1" | "2" | "3";

export function RestructuringView() {
  const [today] = useState(() => new Date());
  const startOptions = useMemo(
    () => Array.from({ length: 6 }, (_, i) => addMonths(toMonth(today), i + 1)),
    [today],
  );
  const [principal, setPrincipal] = useState(5000);
  const [totalDebt, setTotalDebt] = useState(5600);
  const [ratePercent, setRatePercent] = useState(35);
  const [canPay, setCanPay] = useState<"yes" | "no">("yes");
  const [affordable, setAffordable] = useState(400);
  const [term, setTerm] = useState(18);
  const [grace, setGrace] = useState<GraceMonths>("2");
  const [graceKind, setGraceKind] = useState<"full" | "partial">("partial");
  const [startMonth, setStartMonth] = useState(startOptions[0]);
  const [options, setOptions] = useState<RestructuringOption[] | null>(null);
  const [selectedKind, setSelectedKind] = useState<RestructuringOption["kind"]>("reschedule");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit =
    principal > 0 && totalDebt >= principal && ratePercent > 0 && term > Number(grace);

  const simulate = async () => {
    setBusy(true);
    setError(null);
    try {
      const response = await api.restructuring({
        outstanding_principal: principal,
        total_debt: totalDebt,
        annual_rate: ratePercent / 100,
        affordable_installment: canPay === "yes" ? affordable : 0,
        refinance_term_months: term,
        start_month: startMonth,
        grace_months: Number(grace),
        grace_kind: graceKind,
      });
      setOptions(response.options);
      setSelectedKind(response.options[0]?.kind ?? "refinance");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const selected = options?.find((o) => o.kind === selectedKind) ?? options?.[0];
  const graceMonths = selected?.grace_period?.months ?? [];

  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_400px]">
        <Reveal index={0}>
          <Card className="p-7">
            <h2 className="font-display text-[24px] font-bold tracking-[-0.015em]">
              Busca el punto de acuerdo
            </h2>
            <p className="mt-1 max-w-[60ch] text-[14px] text-muted">
              Con la nueva evaluación del cliente, compara reprogramar y refinanciar. Nada cambia
              hasta que el cliente acepte.
            </p>
            <div className="mt-6 grid gap-4 sm:grid-cols-2">
              <MoneyField label="Saldo de capital" value={principal} onChange={setPrincipal} />
              <MoneyField
                label="Deuda total"
                value={totalDebt}
                onChange={setTotalDebt}
                hint="Saldo, intereses y cuotas vencidas"
              />
              <NumberField
                label="TEA"
                value={ratePercent}
                onChange={setRatePercent}
                suffix="%"
                min={1}
                max={299}
                step={0.5}
              />
              <SelectField label="Primera cuota" value={startMonth} onChange={setStartMonth}>
                {startOptions.map((month) => (
                  <option key={month} value={month}>
                    {formatMonthLong(month)}
                  </option>
                ))}
              </SelectField>
            </div>

            <p className="mt-6 text-[14px] font-semibold">¿Hoy puede pagar algo?</p>
            <Segmented
              className="mt-3 max-w-[420px]"
              label="Capacidad hoy"
              value={canPay}
              onChange={setCanPay}
              options={[
                { value: "yes", label: "Sí, algo puede" },
                { value: "no", label: "No, nada" },
              ]}
            />
            {canPay === "yes" && (
              <div className="mt-4 max-w-[280px]">
                <MoneyField
                  label="Cuota que puede pagar"
                  value={affordable}
                  onChange={setAffordable}
                  hint="Según la nueva evaluación"
                />
              </div>
            )}

            <div className="mt-6 grid gap-4 sm:grid-cols-3">
              <NumberField
                label="Plazo del refinanciamiento"
                value={term}
                onChange={setTerm}
                suffix="meses"
                min={1}
                max={60}
              />
              <div>
                <span className="mb-1.5 block text-[13px] font-semibold">Meses de gracia</span>
                <Segmented
                  label="Meses de gracia"
                  value={grace}
                  onChange={setGrace}
                  options={(["0", "1", "2", "3"] as const).map((g) => ({ value: g, label: g }))}
                />
              </div>
              <div>
                <span className="mb-1.5 block text-[13px] font-semibold">Tipo de gracia</span>
                <Segmented
                  label="Tipo de gracia"
                  value={graceKind}
                  onChange={setGraceKind}
                  options={[
                    { value: "partial", label: "Solo intereses" },
                    { value: "full", label: "Total" },
                  ]}
                />
              </div>
            </div>
            {totalDebt < principal && (
              <p className="mt-4 text-[13px] font-medium text-bad">
                La deuda total no puede ser menor que el saldo de capital.
              </p>
            )}
            {error && (
              <div className="mt-5">
                <Notice tone="error">{error}</Notice>
              </div>
            )}
            <PrimaryButton
              icon={Calculator}
              onClick={simulate}
              busy={busy}
              disabled={!canSubmit}
              className="mt-6"
            >
              {busy ? "Simulando…" : "Simular alternativas"}
            </PrimaryButton>
          </Card>
        </Reveal>

        <div className="space-y-5 xl:sticky xl:top-6">
          <Reveal index={1}>
            <Card>
              <p className="text-[14px] font-semibold">Alternativas</p>
              {!options && (
                <p className="mt-2 text-[13.5px] text-muted">
                  Completa los datos y simula para comparar las alternativas.
                </p>
              )}
              {options?.map((option) => (
                <OptionCard
                  key={option.kind}
                  option={option}
                  selected={option.kind === selected?.kind}
                  onSelect={() => setSelectedKind(option.kind)}
                />
              ))}
            </Card>
          </Reveal>
          <Reveal index={2}>
            <p className="flex items-start gap-2 px-3 text-[12.5px] leading-snug text-muted">
              <ArrowRight size={14} className="mt-0.5 shrink-0" />
              Se la explicas al cliente: la acepta o no. Nunca se reprograma sin su aceptación.
            </p>
          </Reveal>
        </div>
      </div>

      {selected && (
        <Reveal index={0}>
          <Card className="p-7">
            <div className="grid gap-3 sm:grid-cols-3">
              {[
                ["Nueva cuota", formatSoles(selected.regular_installment)],
                ["Plazo", `${selected.term_months} meses`],
                ["Paga en total", formatSoles(selected.client_total_cost)],
              ].map(([label, value], i) => (
                <div
                  key={label}
                  className={cx(
                    "rounded-[24px] p-5",
                    i === 0 ? "bg-brand text-white" : "bg-sunken",
                  )}
                >
                  <p className={cx("text-[13px]", i === 0 ? "text-white/90" : "text-muted")}>
                    {label}
                  </p>
                  <p className="tnum mt-1 font-display text-[28px] font-bold tracking-[-0.02em]">
                    {value}
                  </p>
                </div>
              ))}
            </div>
            <p className="mt-3 px-1 text-[13px] text-muted">
              Valor presente para la Caja {formatSoles(selected.lender_pv)}
              {selected.recovery_time_months
                ? ` · recupera la mitad en el mes ${selected.recovery_time_months}`
                : ""}
              {selected.grace_period
                ? ` · gracia en ${selected.grace_period.months.map(formatMonth).join(", ")}`
                : ""}
            </p>
            {selected.notices.length > 0 && (
              <div className="mt-4 space-y-2">
                {selected.notices.map((notice) => (
                  <Notice key={notice}>{notice}</Notice>
                ))}
              </div>
            )}
            <InstallmentBars installments={selected.installments} graceMonths={graceMonths} />
            <InstallmentTable installments={selected.installments} graceMonths={graceMonths} />
          </Card>
        </Reveal>
      )}
    </div>
  );
}
