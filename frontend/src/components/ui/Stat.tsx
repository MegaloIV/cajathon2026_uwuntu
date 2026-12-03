import { cx } from "@/lib/cx";

type StatProps = { label: string; value: string; detail?: string; warning?: boolean };

export function Stat({ label, value, detail, warning }: StatProps) {
  return (
    <div className="rounded-[24px] bg-sunken p-4">
      <p className="text-[12.5px] font-medium text-muted">{label}</p>
      <p
        className={cx(
          "tnum mt-1 font-display text-[24px] font-bold tracking-[-0.02em]",
          warning && "text-bad",
        )}
      >
        {value}
      </p>
      {detail && <p className="mt-0.5 text-[12.5px] leading-snug text-muted">{detail}</p>}
    </div>
  );
}
