import type { SbsRating } from "@/api/types";
import { Segmented } from "@/components/ui/Segmented";
import { SelectField } from "@/components/ui/SelectField";
import type { CreditBureauState } from "./advisorInputs";

const RATINGS: { value: SbsRating; label: string }[] = [
  { value: "normal", label: "Normal" },
  { value: "cpp", label: "CPP (con problemas potenciales)" },
  { value: "deficient", label: "Deficiente" },
  { value: "doubtful", label: "Dudoso" },
  { value: "loss", label: "Pérdida" },
];

type CreditBureauFieldsProps = {
  value: CreditBureauState;
  onChange: (value: CreditBureauState) => void;
};

/** Récord en las centrales de riesgo: solo la calificación SBS, sin datos del cliente. */
export function CreditBureauFields({ value, onChange }: CreditBureauFieldsProps) {
  return (
    <div className="mt-6">
      <p className="text-[13.5px] font-semibold">Centrales de riesgo</p>
      <p className="mb-3 text-[12.5px] text-muted">
        Lo que viste en Sentinel o Equifax. CPP o peor sube la alerta; dudoso o pérdida: no otorgar
        o derivar a comité.
      </p>
      <div className="grid items-end gap-4 sm:grid-cols-2">
        <SelectField
          label="Calificación SBS"
          value={value.rating}
          onChange={(rating) =>
            onChange({ rating: rating as SbsRating | "", overdue: rating ? value.overdue : false })
          }
        >
          <option value="">Sin registrar</option>
          {RATINGS.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </SelectField>
        {value.rating && (
          <div>
            <span className="mb-1.5 block text-[13px] font-semibold">
              ¿Deudas vencidas en otras entidades?
            </span>
            <Segmented
              label="Deudas vencidas en otras entidades"
              value={value.overdue ? "yes" : "no"}
              onChange={(v) => onChange({ ...value, overdue: v === "yes" })}
              options={[
                { value: "no", label: "No" },
                { value: "yes", label: "Sí" },
              ]}
            />
          </div>
        )}
      </div>
    </div>
  );
}
