import type { ReactNode } from "react";
import { formatDateLong } from "@/lib/format";
import { Logo } from "./Logo";

/**
 * Marca una sección que se puede imprimir sola con <ShareActions printTarget={id} />.
 * En pantalla no cambia nada; al imprimir agrega un encabezado con el logo, el nombre de la app,
 * el título y la fecha. Los estilos de impresión están en index.css (@media print).
 */
type PrintAreaProps = { id: string; title: string; children: ReactNode };

export function PrintArea({ id, title, children }: PrintAreaProps) {
  return (
    <div id={id} data-print-root="">
      <div className="print-header hidden items-center gap-4 border-b border-sep-strong pb-3">
        <Logo ink="#1d1d1f" className="h-10 w-auto" />
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-medium text-muted">Cuota Clima · Caja Trujillo</p>
          <p className="font-display text-[18px] font-bold">{title}</p>
        </div>
        <p className="text-[11px] text-muted">{formatDateLong(new Date())}</p>
      </div>
      {children}
    </div>
  );
}
