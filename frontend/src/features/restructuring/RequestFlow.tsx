import { MapPin, ShieldCheck, UserRound } from "lucide-react";
import { useCallback, useState } from "react";
import { api } from "@/api/endpoints";
import { useToast } from "@/components/toast/useToast";
import { Notice } from "@/components/ui/Notice";
import { StatusPill } from "@/components/ui/StatusPill";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { useApiResource } from "@/hooks/useApiResource";
import { advisorLabel } from "@/lib/advisor";
import { cx } from "@/lib/cx";
import { errorMessage } from "@/lib/errorMessage";
import { formatSoles } from "@/lib/format";
import { CheckField } from "./CheckField";
import { ContractCard } from "./ContractCard";
import { OPTION_TEXT, REQUEST_ACTION, REQUEST_STATUS } from "./labels";
import type { RestructuringAction, RestructuringDetail } from "./types";
import { Spinner } from "@/components/ui/Spinner";

type RequestFlowProps = { requestId: string; onChange?: () => void };

/** Estado de una solicitud: acciones (ofrecer, aceptó, rechazó, confirmar), historial y contrato. */
export function RequestFlow({ requestId, onChange }: RequestFlowProps) {
  const { notify } = useToast();
  const manager = isManager(useAuth().user?.role);
  const load = useCallback(() => api.restructuringRequest(requestId), [requestId]);
  const { data, error, loading, reload } = useApiResource(load);
  const [current, setCurrent] = useState<RestructuringDetail | null>(null);
  const [note, setNote] = useState("");
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState<RestructuringAction | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Lo último que respondió una acción manda sobre la carga inicial.
  const detail = current?.id === requestId ? current : data;

  const run = async (action: RestructuringAction) => {
    setBusy(action);
    setActionError(null);
    try {
      const updated = await api.restructuringAction(requestId, {
        action,
        note: note.trim() || null,
        overindebtedness_checked: action === "confirm" ? checked : false,
      });
      setCurrent(updated);
      setNote("");
      notify({
        title: REQUEST_ACTION[action],
        detail:
          action === "confirm"
            ? `Contrato ${updated.contract_number ?? ""} emitido.`
            : "Quedó registrado en la solicitud.",
        tone: "ok",
      });
      onChange?.();
    } catch (e) {
      setActionError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  if (loading && !detail)
    return <p className="mt-5 text-[13.5px] text-muted">Cargando la solicitud…</p>;
  if (error || !detail)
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
          {error ?? "No se pudo leer la solicitud."}
        </Notice>
      </div>
    );

  const status = REQUEST_STATUS[detail.status];
  const needsCheck = detail.allowed_actions.includes("confirm");
  // El gerente ve quién registró la solicitud; el asesor solo ve las suyas.
  const advisor = manager ? advisorLabel(detail.advisor_name, detail.advisor_id) : null;
  return (
    <div className="mt-5 rounded-[28px] bg-sunken p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="inline-flex items-center gap-2 text-[14px] font-semibold">
          <ShieldCheck size={17} className="text-brand" />
          {OPTION_TEXT[detail.kind].title} · {formatSoles(detail.regular_installment)} ×{" "}
          {detail.term_months} meses
        </p>
        <StatusPill tone={status.tone}>{status.label}</StatusPill>
      </div>
      <p className="mt-2 inline-flex items-center gap-1.5 text-[13px] text-muted">
        <MapPin size={14} className="shrink-0" />
        {detail.zone_name
          ? `${detail.zone_name}${detail.region ? `, ${detail.region}` : ""}`
          : "Sin zona registrada (solicitud anterior)"}
      </p>
      {advisor && (
        <p className="mt-1 flex items-center gap-1.5 text-[13px] text-muted">
          <UserRound size={14} className="shrink-0" />
          {advisor}
          {detail.advisor_agency ? ` · ${detail.advisor_agency}` : ""}
        </p>
      )}
      {detail.over_indebtedness_reminder && (
        <p className="mt-3 rounded-[20px] bg-warn-soft px-4 py-3 text-[13px] font-medium text-warn">
          {detail.over_indebtedness_reminder}
        </p>
      )}
      {detail.allowed_actions.length > 0 && (
        <>
          {needsCheck && (
            <CheckField checked={checked} onChange={setChecked} className="mt-4 bg-white">
              Revisé la central de riesgos: el cliente no tomó créditos en otras entidades desde el
              desembolso (no está sobreendeudado).
            </CheckField>
          )}
          <input
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={500}
            placeholder="Nota opcional (sin nombres, DNI ni RUC)"
            className="mt-4 h-12 w-full rounded-full bg-white px-5 text-[14px] outline-none ring-brand transition-shadow placeholder:text-faint focus:ring-2"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            {detail.allowed_actions.map((action) => (
              <button
                key={action}
                type="button"
                onClick={() => run(action)}
                disabled={busy !== null || (action === "confirm" && !checked)}
                className={cx(
                  "pressable inline-flex h-11 items-center gap-2 rounded-full px-5 text-[14px] font-semibold disabled:opacity-50",
                  action === "reject"
                    ? "bg-white text-ink hover:bg-white/70"
                    : "bg-brand text-white hover:bg-brand-hover",
                )}
              >
                {busy === action ? (
                  <>
                    <Spinner /> Guardando…
                  </>
                ) : (
                  REQUEST_ACTION[action]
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
      {detail.contract && <ContractCard contract={detail.contract} />}
      {detail.history.length > 0 && (
        <ol className="mt-5 space-y-2">
          {detail.history.map((change) => (
            <li key={`${change.changed_at}-${change.to_status}`} className="flex gap-3 text-[13px]">
              <span className="tnum shrink-0 text-muted">
                {new Date(change.changed_at).toLocaleString("es-PE", {
                  day: "numeric",
                  month: "short",
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </span>
              <span>
                {REQUEST_STATUS[change.to_status].label}
                {change.note && <span className="text-muted"> · {change.note}</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
