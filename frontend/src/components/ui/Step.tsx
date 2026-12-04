import type { ReactNode } from "react";
import { Card } from "./Card";

type StepProps = { number: number; title: string; detail: string; children: ReactNode };

export function Step({ number, title, detail, children }: StepProps) {
  return (
    <Card>
      <div className="mb-5 flex items-start gap-4">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-brand font-display text-[18px] font-bold text-white">
          {number}
        </span>
        <div className="min-w-0">
          <h2 className="font-display text-[20px] font-bold tracking-[-0.01em]">{title}</h2>
          <p className="text-[13.5px] text-muted">{detail}</p>
        </div>
      </div>
      {children}
    </Card>
  );
}
