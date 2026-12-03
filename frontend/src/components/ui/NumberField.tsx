type NumberFieldProps = {
  label: string;
  value: number;
  onChange: (value: number) => void;
  suffix: string;
  min: number;
  max: number;
  step?: number;
};

export function NumberField({
  label,
  value,
  onChange,
  suffix,
  min,
  max,
  step = 1,
}: NumberFieldProps) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-semibold">{label}</span>
      <span className="tnum flex h-12 items-center gap-1 rounded-full bg-sunken px-5 text-[16px] font-semibold ring-brand transition-shadow focus-within:ring-2">
        <input
          type="number"
          min={min}
          max={max}
          step={step}
          value={value || ""}
          onChange={(e) => onChange(Math.min(max, Math.max(0, Number(e.target.value) || 0)))}
          className="w-full min-w-0 bg-transparent outline-none"
        />
        <span className="whitespace-nowrap text-muted">{suffix}</span>
      </span>
    </label>
  );
}
