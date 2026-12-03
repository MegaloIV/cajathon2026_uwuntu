import { AnimatePresence, motion } from "motion/react";
import { MessageSquareText } from "lucide-react";
import { useState } from "react";
import { api } from "@/api/endpoints";
import type { ProfileResponse } from "@/api/types";
import { Notice } from "@/components/ui/Notice";
import { errorMessage } from "@/lib/errorMessage";
import { EASE_OUT } from "@/lib/motion";

type ConversationImportProps = {
  businessType: string;
  onProfile: (response: ProfileResponse) => void;
};

const MIN_LENGTH = 20;

export function ConversationImport({ businessType, onProfile }: ConversationImportProps) {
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
            <div className="pt-4">
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                rows={4}
                placeholder="Lo que contó el cliente: cuándo vende más o menos, cuánto gana en un mes típico, sus gastos… Sin nombres, DNI ni RUC."
                className="w-full resize-y rounded-[24px] bg-sunken px-5 py-4 text-[14.5px] leading-relaxed outline-none ring-brand transition-shadow placeholder:text-faint focus:ring-2"
              />
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={extract}
                  disabled={busy || text.trim().length < MIN_LENGTH}
                  className="pressable h-11 rounded-full bg-brand px-6 text-[14px] font-semibold text-white hover:bg-brand-hover disabled:opacity-40"
                >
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
    </div>
  );
}
