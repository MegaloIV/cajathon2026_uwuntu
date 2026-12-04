import { AnimatePresence, motion } from "motion/react";
import { MessageSquareText, X } from "lucide-react";
import { useState } from "react";
import { api } from "@/api/endpoints";
import type { BusinessType, ProfileResponse } from "@/api/types";
import { FillDemoButton } from "@/components/ui/FillDemoButton";
import { Notice } from "@/components/ui/Notice";
import { Spinner } from "@/components/ui/Spinner";
import { randomVisitConversation } from "@/lib/demoConversation";
import { errorMessage } from "@/lib/errorMessage";
import { EASE_OUT } from "@/lib/motion";

type ConversationImportProps = {
  businessType: string;
  /** Giro elegido, para que la conversación de prueba sea coherente con él. */
  business?: BusinessType;
  onProfile: (response: ProfileResponse) => void;
  /** Notas del asistente sobre el último perfil (lo que falta confirmar, lo que supuso). */
  notes: string[];
  onDismissNotes: () => void;
};

const MIN_LENGTH = 20;

export function ConversationImport({
  businessType,
  business,
  onProfile,
  notes,
  onDismissNotes,
}: ConversationImportProps) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const extract = async () => {
    setBusy(true);
    setError(null);
    try {
      onProfile(await api.extractProfile(text.trim(), businessType || undefined));
      setOpen(false);
    } catch (e) {
      setError(`${errorMessage(e)} Completa los datos con el formulario.`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mb-6">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="pressable inline-flex items-center gap-2 rounded-full bg-sunken py-2 pl-2 pr-4 text-[13.5px] font-semibold text-muted hover:text-ink"
      >
        <span className="grid h-7 w-7 place-items-center rounded-full bg-white">
          <MessageSquareText size={15} />
        </span>
        Completar con la conversación de la visita
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.3, ease: EASE_OUT }}
            className="overflow-hidden"
          >
            <div className="relative pt-4">
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                rows={4}
                placeholder="Lo que contó el cliente: cuándo vende más o menos, cuánto gana en un mes típico, sus gastos… Sin nombres, DNI ni RUC."
                className="w-full resize-y rounded-[24px] bg-sunken py-4 pl-5 pr-14 text-[14.5px] leading-relaxed outline-none field placeholder:text-faint"
              />
              <FillDemoButton
                onFill={() => setText(randomVisitConversation(business))}
                className="absolute right-2.5 top-[26px] bg-white shadow-[0_1px_2px_rgba(60,20,10,0.08)]"
              />
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={extract}
                  disabled={busy || text.trim().length < MIN_LENGTH}
                  className="pressable inline-flex h-11 items-center gap-2 rounded-full bg-brand px-6 text-[14px] font-semibold text-white hover:bg-brand-hover disabled:opacity-40"
                >
                  {busy && <Spinner />}
                  {busy ? "Leyendo la conversación…" : "Llenar el perfil"}
                </button>
                <span className="text-[12px] text-muted">
                  El asistente solo propone el perfil; la cuota la calcula el motor.
                </span>
              </div>
              {error && (
                <div className="mt-3">
                  <Notice tone="error">{error}</Notice>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      {notes.length > 0 && (
        <div className="mt-4">
          <Notice
            action={
              <button
                type="button"
                onClick={onDismissNotes}
                aria-label="Descartar las notas del asistente"
                className="pressable -my-1 grid h-7 w-7 shrink-0 place-items-center rounded-full text-faint hover:bg-white/70 hover:text-ink"
              >
                <X size={15} />
              </button>
            }
          >
            <p className="text-ink">Notas del asistente: revísalas con el cliente</p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 font-normal">
              {notes.map((note, i) => (
                <li key={i}>{note}</li>
              ))}
            </ul>
          </Notice>
        </div>
      )}
    </div>
  );
}
