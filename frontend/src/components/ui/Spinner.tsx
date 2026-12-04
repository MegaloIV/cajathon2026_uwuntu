import { LoaderCircle } from "lucide-react";
import { cx } from "@/lib/cx";

/** Indicador de carga para botones: se muestra junto al texto mientras la acción corre. */
export function Spinner({ size = 16, className }: { size?: number; className?: string }) {
  return (
    <LoaderCircle
      size={size}
      aria-hidden
      className={cx("shrink-0 motion-safe:animate-spin", className)}
    />
  );
}
