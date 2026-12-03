import type { ReactNode } from "react";
import { cx } from "@/lib/cx";

export type Tone = "ok" | "warn" | "bad" | "neutral" | "brand";

const toneClasses: Record<Tone, string> = {
  ok: "bg-ok-soft text-ok",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
  neutral: "bg-sunken text-muted",
  brand: "bg-brand-soft text-brand-ink",
};

type StatusPillProps = { tone: Tone; children: ReactNode };

export function StatusPill({ tone, children }: StatusPillProps) {
  return (
    <span
      className={cx(
        "inline-flex items-center whitespace-nowrap rounded-full px-3 py-1 text-[12px] font-semibold",
        toneClasses[tone],
      )}
    >
      {children}
    </span>
  );
}
