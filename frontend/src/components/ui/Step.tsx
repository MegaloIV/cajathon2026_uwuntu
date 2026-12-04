import type { ReactNode } from "react";
import { Card } from "./Card";

type StepProps = {
  title: string;
  detail: string;
  /** Acción pequeña arriba a la derecha (por ejemplo, llenar con datos de prueba). */
  action?: ReactNode;
  children: ReactNode;
};

export function Step({ title, detail, action, children }: StepProps) {
  return (
    <Card>
      <div className="mb-5 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-display text-[20px] font-bold tracking-[-0.01em]">{title}</h2>
          <p className="text-[13.5px] text-muted">{detail}</p>
        </div>
        {action}
      </div>
      {children}
    </Card>
  );
}
