import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, RefreshCw, TriangleAlert } from "lucide-react";
import { useEffect, useId, useRef, useState, type FocusEvent } from "react";
import type { EnfenStatus } from "@/api/types";
import { useToast } from "@/components/toast/useToast";
import { Segmented } from "@/components/ui/Segmented";
import { StatusPill } from "@/components/ui/StatusPill";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { ENFEN_DETAIL, ENFEN_LABEL, ENFEN_TONE, MAGNITUDE_LABEL } from "@/features/home/labels";
import { cx } from "@/lib/cx";
import { errorMessage } from "@/lib/errorMessage";
import { formatDateLong } from "@/lib/format";
import { EASE_OUT } from "@/lib/motion";
import { useEnfen } from "./useEnfen";
import { Spinner } from "@/components/ui/Spinner";

type Status = EnfenStatus["status"];
type Magnitude = NonNullable<EnfenStatus["expected_magnitude"]>;

const STATUSES: Status[] = ["inactive", "watch", "alert"];
const MAGNITUDES: Magnitude[] = ["weak", "moderate", "strong", "extraordinary"];

const SMALL_BUTTON =
  "pressable inline-flex h-11 items-center justify-center gap-2 rounded-full px-5 text-[14px] font-semibold";

/**
 * Chip «ENFEN · estado» de la barra superior. Para el asesor es solo informativo; el gerente
 * lo abre para cambiar el estado oficial, con confirmación, porque afecta a todas las
 * evaluaciones nuevas.
 */
export function EnfenChip() {
  const { user } = useAuth();
  const enfen = useEnfen();

  if (enfen.error || (!enfen.data && !enfen.loading))
    return (
      <button
        type="button"
        onClick={enfen.reload}
        title={enfen.error ?? undefined}
        aria-label="Estado ENFEN sin datos. Reintentar"
        className="pressable rounded-full"
      >
        <StatusPill tone="neutral">
          <span className="inline-flex items-center gap-1.5">
            ENFEN · sin datos <RefreshCw size={12} aria-hidden />
          </span>
        </StatusPill>
      </button>
    );
  if (!enfen.data) return <StatusPill tone="neutral">ENFEN · …</StatusPill>;

  const status = enfen.data.status;
  if (!isManager(user?.role))
    return (
      <span title={ENFEN_DETAIL[status]}>
        <StatusPill tone={ENFEN_TONE[status]}>ENFEN · {ENFEN_LABEL[status]}</StatusPill>
      </span>
    );
  return <EnfenMenu current={enfen.data} />;
}

function EnfenMenu({ current }: { current: EnfenStatus }) {
  const { update } = useEnfen();
  const { notify } = useToast();
  const id = useId();
  const wrapperRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const backRef = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<Status>(current.status);
  const [magnitude, setMagnitude] = useState<Magnitude | null>(current.expected_magnitude);

  const nextMagnitude = status === "inactive" ? null : magnitude;
  const unchanged = status === current.status && nextMagnitude === current.expected_magnitude;

  const openMenu = () => {
    setStatus(current.status);
    setMagnitude(current.expected_magnitude);
    setConfirming(false);
    setOpen(true);
  };

  const close = (focusTrigger = true) => {
    if (busy) return;
    setOpen(false);
    setConfirming(false);
    if (focusTrigger) triggerRef.current?.focus();
  };

  // Al abrir, el foco va a la opción elegida; al pasar a la confirmación, a «Volver» (la acción
  // que no cambia nada).
  useEffect(() => {
    if (!open) return;
    if (confirming) backRef.current?.focus();
    else panelRef.current?.querySelector<HTMLElement>('[aria-checked="true"]')?.focus();
  }, [open, confirming]);

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: MouseEvent) => {
      if (!wrapperRef.current?.contains(event.target as Node)) close(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      close();
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  });

  // Si el foco sale del menú con Tab, se cierra (sin devolverlo al chip).
  const onBlur = (event: FocusEvent<HTMLDivElement>) => {
    const next = event.relatedTarget as Node | null;
    if (open && next && !wrapperRef.current?.contains(next)) close(false);
  };

  const apply = async () => {
    setBusy(true);
    try {
      const updated = await update({ status, expected_magnitude: nextMagnitude });
      notify({
        title: `ENFEN en ${ENFEN_LABEL[updated.status].toLowerCase()}`,
        detail: "Las evaluaciones nuevas ya usan este estado.",
        tone: "ok",
      });
      setBusy(false);
      setOpen(false);
      setConfirming(false);
      triggerRef.current?.focus();
    } catch (error) {
      setBusy(false);
      notify({
        title: "No se pudo cambiar el estado ENFEN",
        detail: errorMessage(error),
        tone: "alert",
      });
    }
  };

  const tone = ENFEN_TONE[current.status];
  return (
    // En móvil el menú se ancla a la barra superior (de borde a borde); desde sm, al chip.
    <div ref={wrapperRef} className="sm:relative" onBlur={onBlur}>
      <button
        ref={triggerRef}
        type="button"
        onClick={() => (open ? close() : openMenu())}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? `${id}-panel` : undefined}
        aria-label={`ENFEN: ${ENFEN_LABEL[current.status]}. Cambiar el estado oficial`}
        title="Cambiar el estado oficial del ENFEN"
        className="pressable rounded-full"
      >
        <StatusPill tone={tone}>
          <span className="inline-flex items-center gap-1">
            ENFEN · {ENFEN_LABEL[current.status]}
            <ChevronDown
              size={14}
              strokeWidth={2.4}
              aria-hidden
              className={cx("transition-transform duration-200", open && "rotate-180")}
            />
          </span>
        </StatusPill>
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            ref={panelRef}
            id={`${id}-panel`}
            role="dialog"
            aria-labelledby={`${id}-title`}
            className="absolute top-[calc(100%+8px)] z-40 origin-top-right max-sm:inset-x-4 sm:right-0 sm:w-[380px] rounded-[24px] bg-white p-5 shadow-[0_18px_40px_-16px_rgba(60,20,10,0.3)]"
            initial={{ opacity: 0, scale: 0.96, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, transition: { duration: 0.12 } }}
            transition={{ duration: 0.2, ease: EASE_OUT }}
          >
            <p id={`${id}-title`} className="font-display text-[17px] font-bold">
              Estado oficial del ENFEN
            </p>
            <p className="mt-0.5 text-[12.5px] text-muted">
              Vigente: {ENFEN_LABEL[current.status]}
              {current.expected_magnitude &&
                ` (${MAGNITUDE_LABEL[current.expected_magnitude]})`} · {current.source} ·{" "}
              {formatDateLong(new Date(`${current.issued_on}T00:00:00`))}
            </p>

            {!confirming ? (
              <>
                <p className="mb-1.5 mt-4 text-[13px] font-semibold">Nuevo estado</p>
                <Segmented
                  label="Nuevo estado ENFEN"
                  value={status}
                  onChange={setStatus}
                  options={STATUSES.map((s) => ({ value: s, label: ENFEN_LABEL[s] }))}
                />
                <p className="mt-2 text-[12.5px] leading-snug text-muted">{ENFEN_DETAIL[status]}</p>
                {status !== "inactive" && (
                  <>
                    <p id={`${id}-magnitude`} className="mb-1.5 mt-4 text-[13px] font-semibold">
                      Magnitud esperada <span className="font-normal text-muted">(opcional)</span>
                    </p>
                    <div
                      role="radiogroup"
                      aria-labelledby={`${id}-magnitude`}
                      className="flex flex-wrap gap-1.5"
                    >
                      {[null, ...MAGNITUDES].map((m) => {
                        const active = m === magnitude;
                        return (
                          <button
                            key={m ?? "none"}
                            type="button"
                            role="radio"
                            aria-checked={active}
                            onClick={() => setMagnitude(m)}
                            className={cx(
                              "rounded-full px-3.5 py-1.5 text-[13px] font-semibold transition-colors duration-150",
                              active
                                ? "bg-brand-soft text-brand-ink"
                                : "bg-sunken text-muted hover:text-ink",
                            )}
                          >
                            {m ? capitalize(MAGNITUDE_LABEL[m]) : "Sin indicar"}
                          </button>
                        );
                      })}
                    </div>
                  </>
                )}
                <div className="mt-5 flex flex-wrap justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => close()}
                    className={cx(SMALL_BUTTON, "bg-sunken hover:bg-[#efe9e8]")}
                  >
                    Cancelar
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirming(true)}
                    disabled={unchanged}
                    className={cx(
                      SMALL_BUTTON,
                      "bg-brand text-white enabled:hover:bg-brand-hover disabled:opacity-40",
                    )}
                  >
                    Continuar
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="mt-4 flex items-start gap-3 rounded-[20px] bg-warn-soft px-4 py-3.5 text-[13.5px] leading-snug text-warn">
                  <TriangleAlert size={17} className="mt-0.5 shrink-0" aria-hidden />
                  <div className="min-w-0 font-medium">
                    <p className="font-semibold">
                      Esto cambia el riesgo de todas las evaluaciones nuevas.
                    </p>
                    <p className="mt-1">
                      Pasa de {ENFEN_LABEL[current.status].toLowerCase()} a{" "}
                      <strong>{ENFEN_LABEL[status].toLowerCase()}</strong>
                      {nextMagnitude && ` (magnitud ${MAGNITUDE_LABEL[nextMagnitude]})`} para todos
                      los asesores. Las evaluaciones ya guardadas no cambian.
                    </p>
                  </div>
                </div>
                <div className="mt-5 flex flex-wrap justify-end gap-2">
                  <button
                    ref={backRef}
                    type="button"
                    onClick={() => setConfirming(false)}
                    disabled={busy}
                    className={cx(SMALL_BUTTON, "bg-sunken hover:bg-[#efe9e8] disabled:opacity-40")}
                  >
                    Volver
                  </button>
                  <button
                    type="button"
                    onClick={() => void apply()}
                    disabled={busy}
                    aria-busy={busy}
                    className={cx(
                      SMALL_BUTTON,
                      "bg-brand text-white enabled:hover:bg-brand-hover disabled:opacity-80",
                    )}
                  >
                    {busy ? (
                      <>
                        <Spinner size={14} /> Cambiando…
                      </>
                    ) : (
                      "Sí, cambiar"
                    )}
                  </button>
                </div>
              </>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
