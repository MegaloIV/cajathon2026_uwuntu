import { Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "@/lib/cx";

type NoticeProps = { children: ReactNode; tone?: "info" | "error"; action?: ReactNode };

export function Notice({ children, tone = "info", action }: NoticeProps) {
  const Icon = tone === "error" ? TriangleAlert : Info;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cx(
        "flex items-start gap-3 rounded-[24px] px-5 py-4 text-[13.5px] leading-snug",
        tone === "error" ? "bg-bad-soft text-bad" : "bg-sunken text-muted",
      )}
    >
      <Icon size={17} className="mt-0.5 shrink-0" />
      <div className="min-w-0 flex-1 font-medium">{children}</div>
      {action}
    </div>
  );
}
