import type { ReactNode } from "react";
import { cx } from "@/lib/cx";

type CardProps = { children: ReactNode; className?: string };

export function Card({ children, className = "" }: CardProps) {
  return (
    <section className={cx("panel rounded-[28px] p-6 max-sm:p-4", className)}>{children}</section>
  );
}
