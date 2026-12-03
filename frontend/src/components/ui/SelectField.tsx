import type { ReactNode } from "react";

type SelectFieldProps = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
  hint?: ReactNode;
  disabled?: boolean;
};

export function SelectField({
  label,
  value,
  onChange,
  children,
  hint,
  disabled,
}: SelectFieldProps) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-semibold">{label}</span>
      <span className="flex h-12 items-center rounded-full bg-sunken px-5 text-[15px] font-semibold ring-brand transition-shadow focus-within:ring-2">
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={disabled}
          className="w-full bg-transparent outline-none disabled:text-faint"
        >
          {children}
        </select>
      </span>
      {hint && <span className="mt-1.5 block px-5 text-[12px] text-muted">{hint}</span>}
    </label>
  );
}
