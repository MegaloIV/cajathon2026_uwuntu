import { CloudRain } from "lucide-react";
import type { EarlyWarning } from "@/api/types";
import { Card } from "@/components/ui/Card";
import { StatusPill } from "@/components/ui/StatusPill";
import { formatMonth } from "@/lib/format";
import { WARNING_LABEL, WARNING_TONE } from "./labels";

export function EarlyWarningCard({ warning }: { warning: EarlyWarning }) {
  return (
    <Card>
      <div className="flex items-start gap-4">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-brand-soft text-brand">
          <CloudRain size={19} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[15px] font-semibold">Alerta temprana</p>
            <StatusPill tone={WARNING_TONE[warning.level]}>
              {WARNING_LABEL[warning.level]}
            </StatusPill>
          </div>
          <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">
            {warning.recommendation}
          </p>
          <p className="mt-2 text-[12.5px] text-muted">
            Meses de riesgo: {warning.risk_months.map(formatMonth).join(", ")} · Plazo recomendado
            hasta {warning.max_recommended_term} meses
          </p>
        </div>
      </div>
    </Card>
  );
}
