import { ArrowRight, Calculator, ClipboardCheck } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { RestructuringOption } from "@/api/types";
import { InstallmentBars } from "@/components/InstallmentBars";
import { InstallmentTable } from "@/components/InstallmentTable";
import { PrintArea } from "@/components/PrintArea";
import { ShareActions } from "@/components/ShareActions";
import { useToast } from "@/components/toast/useToast";
import { Card } from "@/components/ui/Card";
import { FillDemoButton } from "@/components/ui/FillDemoButton";
import { MoneyField } from "@/components/ui/MoneyField";
import { Notice } from "@/components/ui/Notice";
import { NumberField } from "@/components/ui/NumberField";
import { PrimaryButton } from "@/components/ui/PrimaryButton";
import { Reveal } from "@/components/ui/Reveal";
import { Segmented } from "@/components/ui/Segmented";
import { SelectField } from "@/components/ui/SelectField";
import { Step } from "@/components/ui/Step";
import { useApiResource } from "@/hooks/useApiResource";
import { cx } from "@/lib/cx";
import {
  pickOtherId,
  randomCashFlow,
  randomNoIncomeMonths,
  randomRestructuringLoan,
} from "@/lib/demoData";
import { errorMessage } from "@/lib/errorMessage";
import {
  addMonths,
  formatMonth,
  formatMonthLong,
  formatSoles,
  MONTH_NAMES,
  MONTH_SHORT,
  toMonth,
} from "@/lib/format";
import { CheckField } from "./CheckField";
import { offerText } from "./clientText";
import { OptionCard } from "./OptionCard";
import { RecentRequests } from "./RecentRequests";
import { RequestFlow } from "./RequestFlow";
import { restructuringFromUrl, setRestructuringInUrl } from "./restructuringUrl";
import type { RestructuringEvaluation, RestructuringEvaluationResult } from "./types";

type GraceMonths = "0" | "1" | "2" | "3";
type CashFlow = { income: number; expenses: number; householdIncome: number; debtPayments: number };

const OFFER_PRINT_ID = "reprogramacion-simulacion";
// El catálogo de zonas (`GET /catalogs/zones`); sin importar de otra feature.
const loadZones = () => api.zones();

export function RestructuringView() {
  const { notify } = useToast();
  const [today] = useState(() => new Date());
  const startOptions = useMemo(
    () => Array.from({ length: 6 }, (_, i) => addMonths(toMonth(today), i + 1)),
    [today],
  );
  const [clientRequested, setClientRequested] = useState(false);
  const zones = useApiResource(loadZones);
  const [zone, setZone] = useState("");
  const [cashFlow, setCashFlow] = useState<CashFlow>({
    income: 4000,
    expenses: 2200,
    householdIncome: 0,
    debtPayments: 300,
  });
  const [noIncomeMonths, setNoIncomeMonths] = useState<number[]>([]);
  const [principal, setPrincipal] = useState(5000);
  const [totalDebt, setTotalDebt] = useState(5600);
  const [ratePercent, setRatePercent] = useState(35);
  const [term, setTerm] = useState(18);
  const [grace, setGrace] = useState<GraceMonths>("2");
  const [graceKind, setGraceKind] = useState<"full" | "partial">("partial");
  const [startMonth, setStartMonth] = useState(startOptions[0]);
  const [evaluation, setEvaluation] = useState<RestructuringEvaluation | null>(null);
  const [result, setResult] = useState<RestructuringEvaluationResult | null>(null);
  const [selectedKind, setSelectedKind] = useState<RestructuringOption["kind"]>("reschedule");
  const [busy, setBusy] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Con ?restructuring=<id> (enlace desde el inicio o al recargar), se abre esa solicitud.
  const [requestId, setRequestId] = useState<string | null>(restructuringFromUrl);
  // Cada vez que se abre una solicitud, se lleva la vista a su seguimiento.
  const [focusFlow, setFocusFlow] = useState(() => (requestId ? 1 : 0));
  const flowRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (focusFlow === 0) return;
    const frame = requestAnimationFrame(() =>
      flowRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
    return () => cancelAnimationFrame(frame);
  }, [focusFlow]);

  const openRequest = (id: string) => {
    setRequestId(id);
    setRestructuringInUrl(id);
    setFocusFlow((n) => n + 1);
  };

  const loadRecent = useCallback(() => api.restructuringRequests(10), []);
  const recent = useApiResource(loadRecent);

  const netBalance =
    cashFlow.income + cashFlow.householdIncome - cashFlow.expenses - cashFlow.debtPayments;
  const zoneInfo = zones.data?.find((z) => z.id === zone);
  const canSubmit =
    clientRequested &&
    zoneInfo !== undefined &&
    cashFlow.income > 0 &&
    noIncomeMonths.length < 12 &&
    principal > 0 &&
    totalDebt >= principal &&
    ratePercent > 0 &&
    term > Number(grace);

  const setFlow = (key: keyof CashFlow) => (value: number) =>
    setCashFlow((current) => ({ ...current, [key]: value }));
  const toggleNoIncome = (month: number) =>
    setNoIncomeMonths((current) =>
      current.includes(month)
        ? current.filter((m) => m !== month)
        : [...current, month].sort((a, b) => a - b),
    );

  // Datos de prueba (botón de dados de cada sección): distintos en cada clic.
  const fillRequestDemo = () => {
    setClientRequested(true);
    setZone(pickOtherId(zones.data ?? [], zone));
  };
  const fillCashFlowDemo = () => {
    setCashFlow(randomCashFlow({ scale: 0.7 }));
    setNoIncomeMonths(randomNoIncomeMonths());
  };
  const fillLoanDemo = () => {
    const demo = randomRestructuringLoan(cashFlow.income, startOptions);
    setPrincipal(demo.principal);
    setTotalDebt(demo.totalDebt);
    setRatePercent(demo.ratePercent);
    setTerm(demo.term);
    setGrace(demo.grace);
    setGraceKind(demo.graceKind);
    setStartMonth(demo.startMonth);
  };

  const simulate = async () => {
    setBusy(true);
    setError(null);
    const body: RestructuringEvaluation = {
      outstanding_principal: principal,
      total_debt: totalDebt,
      annual_rate: ratePercent / 100,
      refinance_term_months: term,
      start_month: startMonth,
      grace_months: Number(grace),
      grace_kind: graceKind,
      profile: {
        no_income_months: noIncomeMonths,
        typical_monthly_income: cashFlow.income,
        fixed_expenses: cashFlow.expenses,
        other_household_income: cashFlow.householdIncome,
        other_debt_payments: cashFlow.debtPayments,
      },
    };
    try {
      const response = await api.restructuringEvaluation(body);
      setEvaluation(body);
      setResult(response);
      setSelectedKind(response.options[0]?.kind ?? "refinance");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const options = result?.options ?? null;
  const selected = options?.find((o) => o.kind === selectedKind) ?? options?.[0];
  const graceMonths = selected?.grace_period?.months ?? [];

  const register = async () => {
    if (!evaluation || !selected) return;
    setRegistering(true);
    setError(null);
    try {
      const created = await api.createRestructuringRequest({
        client_requested: clientRequested,
        zone_id: zone,
        overindebtedness_checked: false,
        evaluation,
        chosen_kind: selected.kind,
      });
      openRequest(created.id);
      recent.reload();
      notify({
        title: "Solicitud registrada",
        detail: "Ahora envíale la simulación al cliente y registra su respuesta.",
        tone: "ok",
      });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setRegistering(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_400px]">
        <div className="space-y-5">
          <Reveal index={0}>
            <Step
              title="El cliente lo solicita"
              detail="Solo se reprograma a pedido del cliente: nunca de oficio."
              action={
                <FillDemoButton
                  onFill={fillRequestDemo}
                  disabled={zones.loading || !zones.data?.length}
                />
              }
            >
              <CheckField checked={clientRequested} onChange={setClientRequested}>
                El cliente solicitó reprogramar o refinanciar su crédito.
              </CheckField>
              <div className="mt-5 sm:max-w-sm">
                <SelectField
                  label="Zona del negocio"
                  value={zone}
                  onChange={setZone}
                  disabled={zones.loading}
                  hint={
                    zoneInfo
                      ? `${zoneInfo.province}, ${zoneInfo.region}`
                      : "Define qué gerente regional ve la solicitud"
                  }
                >
                  {zones.loading && <option>Cargando…</option>}
                  {zones.data?.map((z) => (
                    <option key={z.id} value={z.id}>
                      {z.name}
                    </option>
                  ))}
                </SelectField>
                {zones.error && (
                  <div className="mt-3">
                    <Notice
                      tone="error"
                      action={
                        <button
                          type="button"
                          onClick={zones.reload}
                          className="font-semibold underline"
                        >
                          Reintentar
                        </button>
                      }
                    >
                      {zones.error}
                    </Notice>
                  </div>
                )}
              </div>
            </Step>
          </Reveal>

          <Reveal index={1}>
            <Step
              title="Nueva evaluación: flujo de caja"
              detail="La cuota que puede pagar sale de su flujo de hoy, no de la cuota de antes."
              action={<FillDemoButton onFill={fillCashFlowDemo} />}
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <MoneyField
                  label="Ventas o ingresos del negocio"
                  value={cashFlow.income}
                  onChange={setFlow("income")}
                  hint="En un mes con ingreso, ni el mejor ni el peor"
                />
                <MoneyField
                  label="Gastos del negocio y del hogar"
                  value={cashFlow.expenses}
                  onChange={setFlow("expenses")}
                  hint="Mercadería, alquiler, comida, servicios"
                />
                <MoneyField
                  label="Otros ingresos del hogar"
                  value={cashFlow.householdIncome}
                  onChange={setFlow("householdIncome")}
                  hint="Por ejemplo, el sueldo del cónyuge"
                />
                <MoneyField
                  label="Cuotas en otras entidades"
                  value={cashFlow.debtPayments}
                  onChange={setFlow("debtPayments")}
                  hint="Según la central de riesgos"
                />
              </div>
              <div className="tnum mt-6 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-full bg-sunken px-6 py-4 text-[14px]">
                <span>{formatSoles(cashFlow.income + cashFlow.householdIncome)}</span>
                <span className="text-faint">−</span>
                <span>{formatSoles(cashFlow.expenses)}</span>
                <span className="text-faint">−</span>
                <span>{formatSoles(cashFlow.debtPayments)}</span>
                <span className="text-faint">=</span>
                <span className="font-semibold">Saldo neto {formatSoles(netBalance)}</span>
              </div>
              <p className="mt-6 text-[13px] font-semibold">Meses sin ingreso del negocio</p>
              <p className="text-[12.5px] text-muted">
                Por ejemplo, de la siembra a la cosecha. La cuota es la misma todo el año.
              </p>
              <div className="mt-3 grid grid-cols-6 gap-1.5 sm:grid-cols-12">
                {MONTH_SHORT.map((label, i) => {
                  const month = i + 1;
                  const off = noIncomeMonths.includes(month);
                  return (
                    <button
                      key={label}
                      type="button"
                      onClick={() => toggleNoIncome(month)}
                      aria-pressed={off}
                      aria-label={`${MONTH_NAMES[i]}: ${off ? "sin ingreso" : "con ingreso"}`}
                      className={cx(
                        "pressable h-11 rounded-full text-[12.5px] font-semibold transition-colors",
                        off ? "striped text-white" : "bg-brand-soft text-brand-ink",
                      )}
                    >
                      {label}
                    </button>
                  );
                })}
              </div>
            </Step>
          </Reveal>

          <Reveal index={2}>
            <Step
              title="Crédito actual y condiciones"
              detail="Saldo y deuda de hoy; plazo y gracia si se refinancia."
              action={<FillDemoButton onFill={fillLoanDemo} />}
            >
              <div className="grid gap-4 sm:grid-cols-2">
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
              {!clientRequested ? (
                <p className="mt-4 text-[13px] font-medium text-muted">
                  Marca primero que el cliente lo solicitó.
                </p>
              ) : (
                !zoneInfo && (
                  <p className="mt-4 text-[13px] font-medium text-muted">
                    Elige la zona del negocio.
                  </p>
                )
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
                {busy ? "Simulando…" : "Evaluar y simular"}
              </PrimaryButton>
            </Step>
          </Reveal>
        </div>

        <div className="space-y-5 xl:sticky xl:top-6">
          <Reveal index={1}>
            <Card>
              <p className="text-[14px] font-semibold">Alternativas</p>
              {!result && (
                <p className="mt-2 text-[13.5px] text-muted">
                  Completa la nueva evaluación y simula para comparar las alternativas.
                </p>
              )}
              {result && (
                <p className="tnum mt-2 rounded-[20px] bg-sunken px-4 py-3 text-[13px]">
                  Saldo neto promedio {formatSoles(result.capacity.net_surplus)} · puede pagar hasta{" "}
                  <span className="font-semibold">
                    {formatSoles(result.capacity.affordable_installment)}
                  </span>{" "}
                  al mes ({Math.round(result.capacity.surplus_alpha * 100)} % del saldo)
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
              Se la envías al cliente: la acepta o no. Antes de confirmar, revisa la central de
              riesgos.
            </p>
          </Reveal>
          <Reveal index={3}>
            <RecentRequests
              requests={recent.data?.requests ?? null}
              error={recent.error}
              selectedId={requestId}
              onSelect={openRequest}
            />
          </Reveal>
        </div>
      </div>

      {selected && (
        <Reveal index={0}>
          <Card className="p-7">
            <PrintArea id={OFFER_PRINT_ID} title="Simulación de reprogramación">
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
            </PrintArea>
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <PrimaryButton
                icon={ClipboardCheck}
                onClick={register}
                busy={registering}
                disabled={!clientRequested || !evaluation || !zoneInfo}
              >
                {registering ? "Registrando…" : "Registrar solicitud"}
              </PrimaryButton>
              <ShareActions
                title="Simulación de reprogramación"
                text={offerText(selected)}
                printTarget={OFFER_PRINT_ID}
              />
            </div>
          </Card>
        </Reveal>
      )}

      {requestId && (
        <Reveal index={0}>
          <div ref={flowRef} className="scroll-mt-6">
            <Card className="p-7">
              <h2 className="font-display text-[20px] font-bold tracking-[-0.01em]">
                Seguimiento de la solicitud
              </h2>
              <p className="text-[13.5px] text-muted">
                Ofrece la simulación, registra la respuesta del cliente y, si acepta, confirma para
                emitir el contrato nuevo.
              </p>
              <RequestFlow key={requestId} requestId={requestId} onChange={recent.reload} />
            </Card>
          </div>
        </Reveal>
      )}
    </div>
  );
}
