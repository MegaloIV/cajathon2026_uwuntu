import { Dices } from "lucide-react";
import { cx } from "@/lib/cx";
import { DEMO_FILL_ENABLED } from "@/lib/demoData";

type FillDemoButtonProps = {
  onFill: () => void;
  disabled?: boolean;
  className?: string;
};

const LABEL = "Llenar con datos de prueba";

/**
 * Botón discreto que llena una sección con datos de prueba ficticios, distintos en cada clic,
 * para probar y hacer demos rápido. Se oculta con `VITE_DEMO_FILL=false`.
 */
export function FillDemoButton({ onFill, disabled, className }: FillDemoButtonProps) {
  if (!DEMO_FILL_ENABLED) return null;
  return (
    <button
      type="button"
      onClick={onFill}
      disabled={disabled}
      aria-label={LABEL}
      title={LABEL}
      className={cx(
        "pressable grid h-9 w-9 shrink-0 place-items-center rounded-full bg-sunken text-muted hover:text-ink disabled:opacity-40",
        className,
      )}
    >
      <Dices size={16} aria-hidden />
    </button>
  );
}
