import { api } from "@/api/endpoints";
import { useApiResource } from "@/hooks/useApiResource";
import { cx } from "@/lib/cx";
import { ENFEN_LABEL } from "./enfenLabels";

export function EnfenChip() {
  const { data } = useApiResource(api.enfenStatus);
  if (!data) return null;
  const status = data.status;
  return (
    <span
      title={`${data.source} · ${new Date(`${data.issued_on}T00:00:00`).toLocaleDateString("es-PE")}`}
      className="hidden items-center gap-2.5 rounded-full bg-white py-2.5 pl-3.5 pr-4 text-[13px] font-semibold shadow-[0_1px_2px_rgba(60,20,10,0.05)] md:inline-flex"
    >
      <span className="relative flex h-2.5 w-2.5">
        {status === "alert" && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand opacity-60" />
        )}
        <span
          className={cx(
            "relative h-2.5 w-2.5 rounded-full",
            status === "alert" ? "bg-brand" : status === "watch" ? "bg-warn" : "bg-faint",
          )}
        />
      </span>
      ENFEN · {ENFEN_LABEL[status]}
    </span>
  );
}
