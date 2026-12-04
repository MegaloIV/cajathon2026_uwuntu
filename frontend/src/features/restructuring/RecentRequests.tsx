import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { StatusPill } from "@/components/ui/StatusPill";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { advisorLabel } from "@/lib/advisor";
import { cx } from "@/lib/cx";
import { formatSoles } from "@/lib/format";
import { OPTION_TEXT, REQUEST_STATUS } from "./labels";
import type { RestructuringSummary } from "./types";

type RecentRequestsProps = {
  requests: RestructuringSummary[] | null;
  error: string | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
};

/** Solicitudes recientes: el asesor ve las suyas; el gerente, todas (el regional, las de su región). */
export function RecentRequests({ requests, error, selectedId, onSelect }: RecentRequestsProps) {
  // El gerente ve quién registró cada una; el asesor solo ve las suyas.
  const manager = isManager(useAuth().user?.role);
  return (
    <Card>
      <p className="text-[14px] font-semibold">Solicitudes recientes</p>
      {error && (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      )}
      {!error && requests?.length === 0 && (
        <p className="mt-2 text-[13.5px] text-muted">Aún no hay solicitudes registradas.</p>
      )}
      {!error && !requests && <p className="mt-2 text-[13.5px] text-muted">Cargando…</p>}
      <ul className="mt-2 space-y-2">
        {requests?.map((r) => {
          const status = REQUEST_STATUS[r.status];
          const advisor = manager ? advisorLabel(r.advisor_name, r.advisor_id) : null;
          return (
            <li key={r.id}>
              <button
                type="button"
                onClick={() => onSelect(r.id)}
                aria-pressed={r.id === selectedId}
                className={cx(
                  "pressable w-full rounded-[20px] px-4 py-3 text-left transition-colors",
                  r.id === selectedId ? "bg-brand-soft ring-2 ring-brand" : "bg-sunken",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13.5px] font-semibold">
                    {OPTION_TEXT[r.kind].title} · {formatSoles(r.regular_installment)}
                  </span>
                  <StatusPill tone={status.tone}>{status.label}</StatusPill>
                </div>
                <p className="tnum mt-1 text-[12.5px] text-muted">
                  {new Date(r.created_at).toLocaleDateString("es-PE", {
                    day: "numeric",
                    month: "short",
                    year: "numeric",
                  })}{" "}
                  · {r.term_months} meses
                  {r.zone_name ? ` · ${r.zone_name}` : ""}
                  {advisor ? ` · ${advisor}` : ""}
                  {r.contract_number ? ` · ${r.contract_number}` : ""}
                </p>
              </button>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
