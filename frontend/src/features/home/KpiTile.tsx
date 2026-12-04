import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "@/lib/cx";

type KpiTileProps = {
  icon: LucideIcon;
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  loading?: boolean;
  accent?: boolean;
};

export function KpiTile({ icon: Icon, label, value, detail, loading, accent }: KpiTileProps) {
  return (
    <div
      className={cx(
        "flex h-full flex-col rounded-[28px] p-5",
        accent ? "bg-brand text-white" : "panel",
      )}
    >
      <div className="flex items-center gap-2.5">
        <span
          className={cx(
            "grid h-9 w-9 shrink-0 place-items-center rounded-full",
            accent ? "bg-white/15" : "bg-sunken text-muted",
          )}
        >
          <Icon size={17} />
        </span>
        <p className={cx("text-[13px] font-semibold", accent ? "text-white/85" : "text-muted")}>
          {label}
        </p>
      </div>
      {loading ? (
        <div className="mt-5 space-y-2" aria-hidden>
          <span
            className={cx(
              "block h-8 w-24 animate-pulse rounded-full",
              accent ? "bg-white/20" : "bg-sunken",
            )}
          />
          <span
            className={cx(
              "block h-3.5 w-40 animate-pulse rounded-full",
              accent ? "bg-white/15" : "bg-sunken",
            )}
          />
        </div>
      ) : (
        <>
          <p className="tnum mt-4 font-display text-[32px] font-bold leading-none tracking-[-0.03em]">
            {value}
          </p>
          {detail && (
            <p
              className={cx(
                "mt-2 text-[13px] leading-snug",
                accent ? "text-white/80" : "text-muted",
              )}
            >
              {detail}
            </p>
          )}
        </>
      )}
    </div>
  );
}
