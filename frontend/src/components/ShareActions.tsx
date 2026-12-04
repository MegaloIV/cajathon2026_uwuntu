import { MessageCircle, Printer, Share2 } from "lucide-react";
import type { RefObject } from "react";
import { cx } from "@/lib/cx";
import { useToast } from "./toast/useToast";

export type ShareAction = "print" | "share" | "whatsapp";

/**
 * Botones para imprimir una sección (o guardarla en PDF) y compartir un texto.
 *
 * - `title`: título del documento impreso (nombre del PDF) y del mensaje al compartir.
 * - `text`: texto plano para "Compartir" y "WhatsApp". Para el cliente: claro, sin jerga ni
 *   nombres o DNI. Si falta, solo se muestra "Imprimir / PDF".
 * - `printTarget`: id del elemento a imprimir o un ref a él. Lo ideal es envolver la sección con
 *   <PrintArea id=... title=...>, que agrega el encabezado impreso. Sin `printTarget` se imprime
 *   la página entera.
 * - `actions`: qué botones mostrar (por defecto, los tres).
 * - `className`: clases extra del contenedor (márgenes).
 *
 * Imprimir y compartir no cambian ningún estado de la app ni llaman a la API.
 */
type ShareActionsProps = {
  title: string;
  text?: string;
  printTarget?: string | RefObject<HTMLElement | null>;
  actions?: ShareAction[];
  className?: string;
};

const BUTTON =
  "pressable inline-flex h-14 items-center gap-2 rounded-full px-6 text-[15px] font-semibold";

function resolveTarget(target: ShareActionsProps["printTarget"]) {
  if (!target) return null;
  return typeof target === "string" ? document.getElementById(target) : target.current;
}

export function ShareActions({
  title,
  text,
  printTarget,
  actions = ["print", "share", "whatsapp"],
  className = "",
}: ShareActionsProps) {
  const { notify } = useToast();
  const shareText = text?.trim() ?? "";
  const show = (action: ShareAction) =>
    actions.includes(action) && (action === "print" || shareText.length > 0);

  const print = () => {
    // Si un afterprint anterior no llegó (pasa en algunos navegadores), se limpia aquí.
    document
      .querySelectorAll("[data-print-active]")
      .forEach((element) => element.removeAttribute("data-print-active"));
    const target = resolveTarget(printTarget);
    const previousTitle = document.title;
    // El título del documento es el nombre que el navegador propone para el PDF.
    document.title = `${title} · Cuota Clima`;
    if (target) {
      target.setAttribute("data-print-active", "");
      document.body.classList.add("printing-section");
    }
    const cleanup = () => {
      target?.removeAttribute("data-print-active");
      document.body.classList.remove("printing-section");
      document.title = previousTitle;
    };
    window.addEventListener("afterprint", cleanup, { once: true });
    window.print();
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(shareText);
      notify({
        title: "Texto copiado",
        detail: "Pégalo en el mensaje que le envías al cliente.",
        tone: "info",
      });
    } catch {
      notify({ title: "No se pudo copiar el texto", tone: "alert" });
    }
  };

  const share = async () => {
    if (typeof navigator.share !== "function") return copy();
    try {
      await navigator.share({ title, text: shareText });
    } catch (error) {
      // Cerrar el menú de compartir no es un error; cualquier otra falla cae a copiar.
      if (error instanceof DOMException && error.name === "AbortError") return;
      await copy();
    }
  };

  return (
    <div className={cx("no-print flex flex-wrap items-center gap-3", className)}>
      {show("print") && (
        <button
          type="button"
          onClick={print}
          className={cx(BUTTON, "bg-brand text-white hover:bg-brand-hover")}
        >
          <Printer size={17} /> Imprimir / PDF
        </button>
      )}
      {show("share") && (
        <button
          type="button"
          onClick={() => void share()}
          className={cx(BUTTON, "bg-sunken hover:bg-[#efe9e8]")}
        >
          <Share2 size={17} /> Compartir
        </button>
      )}
      {show("whatsapp") && (
        <a
          href={`https://wa.me/?text=${encodeURIComponent(shareText)}`}
          target="_blank"
          rel="noopener noreferrer"
          className={cx(BUTTON, "bg-sunken hover:bg-[#efe9e8]")}
        >
          <MessageCircle size={17} /> WhatsApp
        </a>
      )}
    </div>
  );
}
