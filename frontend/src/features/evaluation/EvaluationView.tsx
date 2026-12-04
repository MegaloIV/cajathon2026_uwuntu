import { ArrowLeft, Calculator } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { ProfileResponse, Schedule, ScheduleRequest, SchedulesResponse } from "@/api/types";
import { useToast } from "@/components/toast/useToast";
import { FillDemoButton } from "@/components/ui/FillDemoButton";
import { MoneyField } from "@/components/ui/MoneyField";
import { Notice } from "@/components/ui/Notice";
import { NumberField } from "@/components/ui/NumberField";
import { PrimaryButton } from "@/components/ui/PrimaryButton";
import { Reveal } from "@/components/ui/Reveal";
import { SelectField } from "@/components/ui/SelectField";
import { Step } from "@/components/ui/Step";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { setEvaluationInUrl } from "@/features/history/evaluationUrl";
import {
  pickOtherId,
  randomCashFlow,
  randomCreditBureau,
  randomEvents,
  randomLoan,
  randomSeason,
} from "@/lib/demoData";
import { errorMessage } from "@/lib/errorMessage";
import { addMonths, formatDateLong, formatMonthLong, formatSoles, toMonth } from "@/lib/format";
import { AdvisorSummaryCard, type ResultsView } from "./AdvisorSummaryCard";
import { preloadTexts } from "./aiTexts";
import { ClientExplanation } from "./ClientExplanation";
import { CommitteeNote } from "./CommitteeNote";
import { ConversationImport } from "./ConversationImport";
import {
  EMPTY_CREDIT_BUREAU,
  toCreditBureau,
  toExpectedEvent,
  type CreditBureauState,
  type EventDraft,
} from "./advisorInputs";
import { CreditBureauFields } from "./CreditBureauFields";
import { CycleSection } from "./CycleSection";
import { EarlyWarningCard } from "./EarlyWarningCard";
import { ExpectedEventsEditor } from "./ExpectedEventsEditor";
import { SECTOR_LABEL } from "./labels";
import { PlanBSection } from "./PlanBSection";
import { RiskCard } from "./RiskCard";
import { SchedulesSection } from "./SchedulesSection";
import { SeasonPicker } from "./SeasonPicker";
import {
  cycleMonth,
  EMPTY_SEASON,
  profileToSeason,
  seasonToProfile,
  type SeasonMonths,
} from "./seasonMonths";
import { useCatalogs } from "./useCatalogs";

const DEFAULT_ZONE = "el_porvenir";

type CashFlow = { income: number; expenses: number; householdIncome: number; debtPayments: number };
type Loan = { amount: number; termMonths: number; ratePercent: number; startMonth: string };

export function EvaluationView() {
  const { notify } = useToast();
  const catalogs = useCatalogs();
  const [today] = useState(() => new Date());
  const startOptions = useMemo(
    () => Array.from({ length: 12 }, (_, i) => addMonths(toMonth(today), i + 1)),
    [today],
  );

  const [businessType, setBusinessType] = useState("");
  const [zone, setZone] = useState("");
  const [cashFlow, setCashFlow] = useState<CashFlow>({
    income: 9000,
    expenses: 6500,
    householdIncome: 0,
    debtPayments: 300,
  });
  const [season, setSeason] = useState<SeasonMonths>(EMPTY_SEASON);
  const [loan, setLoan] = useState<Loan>({
    amount: 6000,
    termMonths: 12,
    ratePercent: 35,
    startMonth: startOptions[0],
  });
  const [creditBureau, setCreditBureau] = useState<CreditBureauState>(EMPTY_CREDIT_BUREAU);
  /** Notas del asistente al llenar el perfil con la conversación (datos que faltan, supuestos). */
  const [assistantNotes, setAssistantNotes] = useState<string[]>([]);
  const [events, setEvents] = useState<EventDraft[]>([]);
  const { user } = useAuth();
  // El asesor no tiene tiempo para el análisis: ve lo simple; el gerente, todo el detalle.
  const [detail, setDetail] = useState<ResultsView>(() =>
    isManager(user?.role) ? "full" : "simple",
  );
  const [result, setResult] = useState<SchedulesResponse | null>(null);
  const [sentRequest, setSentRequest] = useState<ScheduleRequest | null>(null);
  const [chosenKind, setChosenKind] = useState<Schedule["kind"]>("seasonal");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Formulario o resultados: los resultados reemplazan al formulario en la misma pantalla. */
  const [view, setView] = useState<"form" | "results">("form");
  // Cancela la precarga del sustento y la explicación que siga en camino: al calcular otra
  // solicitud o al salir de la pantalla.
  const cancelPreload = useRef<() => void>(() => {});
  useEffect(() => () => cancelPreload.current(), []);

  const show = (next: "form" | "results") => {
    setView(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const selectedBusiness = businessType || catalogs.businessTypes[0]?.id || "";
  const businessInfo = catalogs.businessTypes.find((b) => b.id === selectedBusiness);
  const selectedZone =
    zone || catalogs.zones.find((z) => z.id === DEFAULT_ZONE)?.id || catalogs.zones[0]?.id || "";
  const zoneInfo = catalogs.zones.find((z) => z.id === selectedZone);
  const sectors = useMemo(
    () => [...new Set(catalogs.businessTypes.map((b) => b.sector))],
    [catalogs.businessTypes],
  );
  const netBalance =
    cashFlow.income + cashFlow.householdIncome - cashFlow.expenses - cashFlow.debtPayments;
  const termMonths = useMemo(
    () =>
      Array.from({ length: Math.max(1, loan.termMonths) }, (_, i) => addMonths(loan.startMonth, i)),
    [loan.startMonth, loan.termMonths],
  );
  const canSubmit =
    Boolean(selectedBusiness && selectedZone) &&
    cashFlow.income > 0 &&
    loan.amount > 0 &&
    loan.termMonths >= 1 &&
    loan.ratePercent > 0;

  const setFlow = (key: keyof CashFlow) => (value: number) =>
    setCashFlow((current) => ({ ...current, [key]: value }));
  const setLoanField = (key: "amount" | "termMonths" | "ratePercent") => (value: number) =>
    setLoan((current) => ({ ...current, [key]: value }));

  // Datos de prueba (botón de dados de cada sección): distintos en cada clic.
  const fillBusinessDemo = () => {
    setBusinessType(pickOtherId(catalogs.businessTypes, selectedBusiness));
    setZone(pickOtherId(catalogs.zones, selectedZone));
  };
  const fillCashFlowDemo = () => {
    setCashFlow(randomCashFlow({ businessId: selectedBusiness }));
    setCreditBureau(randomCreditBureau());
  };
  const fillSeasonDemo = () => {
    setSeason(randomSeason(selectedBusiness, businessInfo?.sector));
    setEvents(Math.random() < 0.5 ? randomEvents(termMonths) : []);
  };
  const fillLoanDemo = () => setLoan(randomLoan(netBalance, startOptions));

  const applyProfile = (response: ProfileResponse) => {
    const { profile, origin, notices } = response;
    setCashFlow({
      income: profile.typical_monthly_income,
      expenses: profile.fixed_expenses,
      householdIncome: profile.other_household_income ?? 0,
      debtPayments: profile.other_debt_payments ?? 0,
    });
    setSeason(profileToSeason(profile));
    // El asistente solo copia lo que pidió el cliente: el asesor lo revisa antes de calcular.
    const requested = response.loan_request;
    const notes = notices.slice(1);
    if (requested) {
      const startMonth = requested.first_payment_month;
      const validStart = startMonth && startOptions.includes(startMonth) ? startMonth : null;
      if (startMonth && !validStart) {
        notes.push(
          `La primera cuota que pidió (${formatMonthLong(startMonth)}) no está entre las opciones: elige el mes en «Primera cuota».`,
        );
      }
      setLoan((current) => ({
        amount: requested.amount ?? current.amount,
        termMonths: requested.term_months ?? current.termMonths,
        ratePercent:
          requested.annual_rate != null
            ? Math.round(requested.annual_rate * 10000) / 100
            : current.ratePercent,
        startMonth: validStart ?? current.startMonth,
      }));
    }
    if (response.credit_bureau) {
      setCreditBureau({
        rating: response.credit_bureau.sbs_rating,
        overdue: response.credit_bureau.has_overdue_debts ?? false,
      });
    }
    const newBusiness = catalogs.businessTypes.find((b) => b.id === response.business_type);
    const businessChanged = Boolean(newBusiness && newBusiness.id !== selectedBusiness);
    if (newBusiness) setBusinessType(newBusiness.id);
    setAssistantNotes(notes);
    notify({
      title: origin === "llm" ? "Perfil propuesto por el asistente" : "Perfil de ejemplo",
      detail:
        businessChanged && newBusiness
          ? `Se cambió el giro a «${newBusiness.name}». Revisa todo con el cliente antes de calcular.`
          : (notices[0] ?? "Revísalo con el cliente antes de calcular."),
      tone: "info",
    });
  };

  const calculate = async () => {
    setBusy(true);
    setError(null);
    try {
      const body: ScheduleRequest = {
        business_type: selectedBusiness,
        zone: selectedZone,
        amount: loan.amount,
        term_months: loan.termMonths,
        annual_rate: loan.ratePercent / 100,
        start_month: loan.startMonth,
        profile: {
          ...seasonToProfile(season),
          typical_monthly_income: cashFlow.income,
          fixed_expenses: cashFlow.expenses,
          other_household_income: cashFlow.householdIncome,
          other_debt_payments: cashFlow.debtPayments,
        },
        credit_bureau: toCreditBureau(creditBureau),
        expected_events: events.map(toExpectedEvent),
      };
      const response = await api.schedules(body);
      setResult(response);
      setEvaluationInUrl(response.evaluation_id ?? null); // al recargar, se abre en el historial
      setSentRequest(body);
      // El que recomienda la API (puede ser la cuota fija si el estacional no baja el atraso).
      const firstKind =
        response.summary?.recommended_schedule ??
        (response.schedules.some((s) => s.kind === "seasonal_plan_b" && s.plan_b)
          ? "seasonal_plan_b"
          : "seasonal");
      setChosenKind(firstKind);
      // La IA tarda segundos: el sustento y la explicación del cronograma que se muestra primero
      // empiezan a escribirse ya, para que al abrirlos estén avanzados o listos.
      cancelPreload.current();
      const firstSchedule = response.schedules.find((s) => s.kind === firstKind);
      cancelPreload.current = firstSchedule ? preloadTexts(body, firstSchedule) : () => {};
      show("results");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const planB = result?.schedules.find((s) => s.kind === "seasonal_plan_b");
  const chosenSchedule =
    result?.schedules.find((s) => s.kind === chosenKind) ?? result?.schedules[0] ?? null;
  // Simple oculta el ciclo y los cronogramas; sin resumen (no debería pasar), se ve todo.
  const showDetail = detail === "full" || !result?.summary;
  const businessName =
    catalogs.businessTypes.find((b) => b.id === sentRequest?.business_type)?.name ?? "";
  const zoneName = catalogs.zones.find((z) => z.id === sentRequest?.zone)?.name ?? "";

  const sidebar = (
    <>
      <Reveal index={1}>
        <RiskCard result={view === "results" ? result : null} />
      </Reveal>
      {view === "results" && result?.early_warning && (
        <Reveal index={2}>
          <EarlyWarningCard warning={result.early_warning} />
        </Reveal>
      )}
      {view === "results" && result && result.notices.length > 0 && (
        <Reveal index={3} className="space-y-2">
          {result.notices.map((notice) => (
            <Notice key={notice}>{notice}</Notice>
          ))}
        </Reveal>
      )}
    </>
  );

  if (view === "results" && result && sentRequest) {
    return (
      <div className="space-y-5">
        <Reveal index={0}>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => show("form")}
              className="pressable inline-flex h-11 items-center gap-2 rounded-full bg-white pl-3 pr-5 text-[14px] font-semibold shadow-[0_1px_2px_rgba(60,20,10,0.05)] hover:bg-surface-alt"
            >
              <span className="grid h-7 w-7 place-items-center rounded-full bg-sunken">
                <ArrowLeft size={15} />
              </span>
              Editar datos
            </button>
            <p className="tnum min-w-0 text-[13.5px] text-muted">
              {[
                businessName,
                zoneName,
                formatSoles(sentRequest.amount),
                `${sentRequest.term_months} meses`,
                `TEA ${Math.round(sentRequest.annual_rate * 1000) / 10} %`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
        </Reveal>

        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_440px]">
          <div className="min-w-0 space-y-5">
            {result.summary && (
              <Reveal index={1}>
                <AdvisorSummaryCard
                  summary={result.summary}
                  view={detail}
                  onViewChange={setDetail}
                />
              </Reveal>
            )}
            {/* Simple: sin gráficos ni tablas de escenarios, pero con el plan B y el sustento. */}
            {showDetail && (
              <Reveal index={1}>
                <SchedulesSection
                  schedules={result.schedules}
                  kind={chosenKind}
                  onKindChange={setChosenKind}
                  amount={sentRequest.amount}
                />
              </Reveal>
            )}
            {showDetail && result.cycle && (
              <Reveal index={2}>
                <CycleSection cycle={result.cycle} />
              </Reveal>
            )}
            {planB && (
              <Reveal index={3}>
                <PlanBSection schedule={planB} evaluationId={result.evaluation_id ?? null} />
              </Reveal>
            )}
            {chosenSchedule && (
              <Reveal index={4}>
                <ClientExplanation request={sentRequest} schedule={chosenSchedule} />
              </Reveal>
            )}
            <Reveal index={4}>
              <CommitteeNote request={sentRequest} chosenSchedule={chosenKind} />
            </Reveal>
          </div>
          <div className="space-y-5 xl:sticky xl:top-6">{sidebar}</div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {catalogs.error && (
        <Notice
          tone="error"
          action={
            <button type="button" onClick={catalogs.reload} className="font-semibold underline">
              Reintentar
            </button>
          }
        >
          {catalogs.error}
        </Notice>
      )}

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_440px]">
        <div className="space-y-5">
          <Reveal index={0}>
            <Step
              title="Negocio y zona"
              detail="Cualquier actividad del cliente, del catálogo de giros, y la zona donde trabaja."
              action={
                <FillDemoButton
                  onFill={fillBusinessDemo}
                  disabled={catalogs.loading || catalogs.businessTypes.length === 0}
                />
              }
            >
              <div className="grid gap-4 md:grid-cols-3">
                <SelectField
                  label="Actividad del cliente"
                  value={selectedBusiness}
                  onChange={setBusinessType}
                  disabled={catalogs.loading}
                >
                  {catalogs.loading && <option>Cargando…</option>}
                  {sectors.map((sector) => (
                    <optgroup key={sector} label={SECTOR_LABEL[sector] ?? sector}>
                      {catalogs.businessTypes
                        .filter((b) => b.sector === sector)
                        .map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.name}
                          </option>
                        ))}
                    </optgroup>
                  ))}
                </SelectField>
                <SelectField
                  label="Zona del negocio"
                  value={selectedZone}
                  onChange={setZone}
                  disabled={catalogs.loading}
                  hint={zoneInfo && `${zoneInfo.province}, ${zoneInfo.region}`}
                >
                  {catalogs.loading && <option>Cargando…</option>}
                  {catalogs.zones.map((z) => (
                    <option key={z.id} value={z.id}>
                      {z.name}
                    </option>
                  ))}
                </SelectField>
                <div>
                  <span className="mb-1.5 block text-[13px] font-semibold">
                    Fecha de evaluación
                  </span>
                  <span className="tnum flex h-12 items-center rounded-full bg-sunken px-5 text-[15px] font-semibold">
                    {formatDateLong(today)}
                  </span>
                </div>
              </div>
            </Step>
          </Reveal>

          <Reveal index={1}>
            <Step
              title="Flujo de caja de un mes típico"
              detail="Ingresos menos todo lo que sale: negocio, hogar y cuotas en otras entidades."
              action={<FillDemoButton onFill={fillCashFlowDemo} />}
            >
              <ConversationImport
                businessType={selectedBusiness}
                business={businessInfo}
                onProfile={applyProfile}
                notes={assistantNotes}
                onDismissNotes={() => setAssistantNotes([])}
              />
              <div className="grid gap-4 sm:grid-cols-2">
                <MoneyField
                  label="Ventas o ingresos del negocio"
                  value={cashFlow.income}
                  onChange={setFlow("income")}
                  hint="En un mes típico, ni el mejor ni el peor"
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
                  hint="Mibanco, BCP, otras cajas"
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
              <CreditBureauFields value={creditBureau} onChange={setCreditBureau} />
            </Step>
          </Reveal>

          <Reveal index={2}>
            <Step
              title="Temporada del negocio"
              detail="Lo que contó el cliente: en qué meses vende más, menos o no tiene ingreso del negocio."
              action={<FillDemoButton onFill={fillSeasonDemo} />}
            >
              <SeasonPicker season={season} onToggle={(i) => setSeason((s) => cycleMonth(s, i))} />
              <ExpectedEventsEditor events={events} onChange={setEvents} months={termMonths} />
            </Step>
          </Reveal>

          <Reveal index={3}>
            <Step
              title="Crédito"
              detail="Monto, plazo y tasa del préstamo que se evalúa."
              action={<FillDemoButton onFill={fillLoanDemo} />}
            >
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <MoneyField label="Monto" value={loan.amount} onChange={setLoanField("amount")} />
                <NumberField
                  label="Plazo"
                  value={loan.termMonths}
                  onChange={setLoanField("termMonths")}
                  suffix="meses"
                  min={1}
                  max={60}
                />
                <NumberField
                  label="TEA"
                  value={loan.ratePercent}
                  onChange={setLoanField("ratePercent")}
                  suffix="%"
                  min={1}
                  max={299}
                  step={0.5}
                />
                <SelectField
                  label="Primera cuota"
                  value={loan.startMonth}
                  onChange={(startMonth) => setLoan((current) => ({ ...current, startMonth }))}
                >
                  {startOptions.map((month) => (
                    <option key={month} value={month}>
                      {formatMonthLong(month)}
                    </option>
                  ))}
                </SelectField>
              </div>
              {error && (
                <div className="mt-5">
                  <Notice tone="error">{error}</Notice>
                </div>
              )}
              <PrimaryButton
                icon={Calculator}
                onClick={calculate}
                busy={busy}
                disabled={!canSubmit}
                className="mt-6"
              >
                {busy ? "Calculando…" : "Calcular cronogramas"}
              </PrimaryButton>
            </Step>
          </Reveal>
        </div>

        <div className="space-y-5 xl:sticky xl:top-6">
          {sidebar}
          {result && sentRequest && (
            <button
              type="button"
              onClick={() => show("results")}
              className="pressable flex w-full items-center justify-center gap-2 rounded-full bg-white py-3.5 text-[14px] font-semibold shadow-[0_1px_2px_rgba(60,20,10,0.05)] hover:bg-surface-alt"
            >
              Ver el último resultado
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
