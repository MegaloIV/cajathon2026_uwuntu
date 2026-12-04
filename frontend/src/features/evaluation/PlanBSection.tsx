import { ShieldCheck } from "lucide-react";
import { useCallback, useState } from "react";
import { api } from "@/api/endpoints";
import type { PlanBAction, Schedule } from "@/api/types";
import { InstallmentBars } from "@/components/InstallmentBars";
import { PrintArea } from "@/components/PrintArea";
import { ShareActions } from "@/components/ShareActions";
import { useToast } from "@/components/toast/useToast";
import { Notice } from "@/components/ui/Notice";
import { StatusPill } from "@/components/ui/StatusPill";
import { Step } from "@/components/ui/Step";
import { useApiResource } from "@/hooks/useApiResource";
import { cx } from "@/lib/cx";
import { errorMessage } from "@/lib/errorMessage";
import { formatMonth, formatSoles } from "@/lib/format";
import { PLAN_B_ACTION, PLAN_B_STATUS } from "./labels";
import { planBShareText } from "./shareText";
import { Spinner } from "@/components/ui/Spinner";

const PRINT_ID = "print-plan-b";

type PlanBSectionProps = { schedule: Schedule; evaluationId: string | null };

export function PlanBSection({ schedule, evaluationId }: PlanBSectionProps) {
  const planB = schedule.plan_b;
  return (
    <PrintArea id={PRINT_ID} title="Plan B de reserva para su crédito">
      <Step
        title="Plan B de reserva"
        detail="Se habilita con el aviso oficial del ENFEN en zonas de alto riesgo. Se ofrece con la simulación y se aplica solo si el cliente acepta."
      >
        {!planB ? (
          <Notice>
            Para este crédito no hay plan B: la zona no tiene alto riesgo o el plan B no reduce el
            atraso frente al cronograma estacional.
          </Notice>
        ) : (
          <>
            <div className="print-keep grid gap-3 sm:grid-cols-3">
              <div className="rounded-[24px] bg-brand p-5 text-white">
                <p className="text-[13px] text-white/90">Cuota mínima si se activa</p>
                <p className="tnum mt-1 font-display text-[28px] font-bold tracking-[-0.02em]">
                  {formatSoles(planB.minimum_installment)}
                </p>
              </div>
              <div className="rounded-[24px] bg-sunken p-5">
                <p className="text-[13px] text-muted">Meses en que se puede activar</p>
                <p className="mt-1 text-[15px] font-semibold">
                  {planB.activatable_months.map(formatMonth).join(", ")}
                </p>
              </div>
              <div className="rounded-[24px] bg-sunken p-5">
                <p className="text-[13px] text-muted">Meses en que recupera</p>
                <p className="mt-1 text-[15px] font-semibold">
                  {planB.recovery_months.map(formatMonth).join(", ")}
                </p>
              </div>
            </div>
            <p className="mt-3 px-1 text-[13px] text-muted">Disparador: {planB.trigger}</p>
            <div className="print-keep">
              <InstallmentBars
                installments={planB.installments_if_accepted.map((i) => ({
                  ...i,
                  interest_only: false,
                }))}
              />
            </div>
            <p className="mt-1 px-1 text-[12.5px] text-muted">
              Cuotas si el cliente acepta. Mientras no acepte, rigen las del cronograma.
            </p>
            <p className="mt-4 hidden text-[12px] text-muted print:block">
              El plan B se aplica solo si el cliente lo acepta. Simulación referencial: las cuotas
              finales se confirman con la Caja.
            </p>
            <ShareActions
              className="mt-5"
              title="Plan B de reserva"
              text={planBShareText(planB)}
              printTarget={PRINT_ID}
            />
            {evaluationId ? (
              <div className="no-print">
                <PlanBFlow evaluationId={evaluationId} />
              </div>
            ) : (
              <div className="no-print mt-5">
                <Notice>
                  Esta evaluación no se guardó (modo sin conexión), así que el plan B no se puede
                  ofrecer desde aquí.
                </Notice>
              </div>
            )}
          </>
        )}
      </Step>
    </PrintArea>
  );
}

function PlanBFlow({ evaluationId }: { evaluationId: string }) {
  const { notify } = useToast();
  const load = useCallback(() => api.planB(evaluationId), [evaluationId]);
  const { data, error, loading, reload } = useApiResource(load);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<PlanBAction | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const run = async (action: PlanBAction) => {
    setBusy(action);
    setActionError(null);
    try {
      await api.planBAction(evaluationId, action, note);
      setNote("");
      notify({
        title: PLAN_B_ACTION[action],
        detail: "Quedó registrado en la evaluación.",
        tone: "ok",
      });
      reload();
    } catch (e) {
      setActionError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  if (loading && !data)
    return <p className="mt-5 text-[13.5px] text-muted">Cargando el estado del plan B…</p>;
  if (error || !data)
    return (
      <div className="mt-5">
        <Notice
          tone="error"
          action={
            <button type="button" onClick={reload} className="font-semibold underline">
              Reintentar
            </button>
          }
        >
          {error ?? "No se pudo leer el estado del plan B."}
        </Notice>
      </div>
    );

  const status = PLAN_B_STATUS[data.status];
  return (
    <div className="mt-6 rounded-[28px] bg-sunken p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="inline-flex items-center gap-2 text-[14px] font-semibold">
          <ShieldCheck size={17} className="text-brand" /> Estado del plan B
        </p>
        <StatusPill tone={status.tone}>{status.label}</StatusPill>
      </div>
      {data.over_indebtedness_reminder && (
        <p className="mt-3 rounded-[20px] bg-warn-soft px-4 py-3 text-[13px] font-medium text-warn">
          {data.over_indebtedness_reminder}
        </p>
      )}
      {data.allowed_actions.length > 0 && (
        <>
          <input
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={500}
            placeholder="Nota opcional (sin nombres, DNI ni RUC)"
            className="mt-4 h-12 w-full rounded-full bg-white px-5 text-[14px] outline-none field placeholder:text-faint"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            {data.allowed_actions.map((action) => (
              <button
                key={action}
                type="button"
                onClick={() => run(action)}
                disabled={busy !== null}
                className={cx(
                  "pressable inline-flex h-11 items-center gap-2 rounded-full px-5 text-[14px] font-semibold disabled:opacity-50",
                  action === "reject" || action === "revert"
                    ? "bg-white text-ink hover:bg-white/70"
                    : "bg-brand text-white hover:bg-brand-hover",
                )}
              >
                {busy === action ? (
                  <>
                    <Spinner /> Guardando…
                  </>
                ) : (
                  PLAN_B_ACTION[action]
                )}
              </button>
            ))}
          </div>
        </>
      )}
      {actionError && (
        <div className="mt-3">
          <Notice tone="error">{actionError}</Notice>
        </div>
      )}
      {data.history.length > 0 && (
        <ol className="mt-5 space-y-2">
          {data.history.map((change) => (
            <li key={change.changed_at} className="flex gap-3 text-[13px]">
              <span className="tnum shrink-0 text-muted">
                {new Date(change.changed_at).toLocaleString("es-PE", {
                  day: "numeric",
                  month: "short",
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </span>
              <span>
                {PLAN_B_STATUS[change.to_status].label}
                {change.note && <span className="text-muted"> · {change.note}</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
