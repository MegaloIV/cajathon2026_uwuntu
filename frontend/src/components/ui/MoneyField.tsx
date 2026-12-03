type MoneyFieldProps = {
  label: string;
  value: number;
  onChange: (value: number) => void;
  hint?: string;
};

export function MoneyField({ label, value, onChange, hint }: MoneyFieldProps) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-semibold">{label}</span>
      <span className="flex h-12 items-center gap-2 rounded-full bg-sunken px-5 ring-brand transition-shadow focus-within:ring-2">
        <span className="text-[14px] font-semibold text-muted">S/</span>
        <input
          inputMode="numeric"
          value={value ? value.toLocaleString("en-US") : ""}
          placeholder="0"
          onChange={(e) => onChange(Number(e.target.value.replace(/[^0-9]/g, "")) || 0)}
          className="tnum h-full w-full min-w-0 bg-transparent text-[16px] font-semibold outline-none"
        />
      </span>
      {hint && <span className="mt-1 block px-5 text-[12px] text-muted">{hint}</span>}
    </label>
  );
}
