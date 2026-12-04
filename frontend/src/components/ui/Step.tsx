import type { ReactNode } from "react";
import { Card } from "./Card";

type StepProps = { title: string; detail: string; children: ReactNode };

export function Step({ title, detail, children }: StepProps) {
  return (
    <Card>
      <div className="mb-5 min-w-0">
        <h2 className="font-display text-[20px] font-bold tracking-[-0.01em]">{title}</h2>
        <p className="text-[13.5px] text-muted">{detail}</p>
      </div>
      {children}
    </Card>
  );
}
