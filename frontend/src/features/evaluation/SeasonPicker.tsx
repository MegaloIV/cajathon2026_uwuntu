import { cx } from "@/lib/cx";
import { MONTH_NAMES, MONTH_SHORT } from "@/lib/format";
import type { MonthKind, SeasonMonths } from "./seasonMonths";

const KIND_LABEL: Record<MonthKind, string> = {
  normal: "normal",
  strong: "vende más",
  weak: "vende menos",
  none: "sin ingreso del negocio",
};

const KIND_CLASS: Record<MonthKind, string> = {
  strong: "bg-brand text-white",
  normal: "bg-brand-soft text-brand-ink",
  weak: "bg-white text-faint ring-1 ring-inset ring-sep-strong",
  none: "striped text-white",
};

type SeasonPickerProps = { season: SeasonMonths; onToggle: (index: number) => void };

export function SeasonPicker({ season, onToggle }: SeasonPickerProps) {
  return (
    <div>
      <div className="grid grid-cols-6 gap-1.5 sm:grid-cols-12">
        {season.map((kind, i) => (
          <button
            key={i}
            type="button"
            onClick={() => onToggle(i)}
            title={`${MONTH_NAMES[i]}: ${KIND_LABEL[kind]}`}
            aria-label={`${MONTH_NAMES[i]}: ${KIND_LABEL[kind]}`}
            className={cx(
              "pressable h-11 rounded-full text-[12.5px] font-semibold transition-colors",
              KIND_CLASS[kind],
            )}
          >
            {MONTH_SHORT[i]}
          </button>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-brand" />
          Vende más
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-brand-soft" />
          Normal
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-white ring-1 ring-sep-strong" />
          Vende menos
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="striped h-2.5 w-2.5 rounded-full" />
          Sin ingreso (ciclo productivo)
        </span>
        <span>Toca un mes para cambiarlo</span>
      </div>
    </div>
  );
}
