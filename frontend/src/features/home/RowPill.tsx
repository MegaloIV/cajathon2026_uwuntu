import type { ReactNode } from "react";
import { StatusPill, type Tone } from "@/components/ui/StatusPill";

type RowPillProps = { tone: Tone; children: ReactNode };

/** StatusPill para filas con fondo bg-sunken: el tono neutro va en blanco para que se vea. */
export function RowPill({ tone, children }: RowPillProps) {
  if (tone !== "neutral") return <StatusPill tone={tone}>{children}</StatusPill>;
  return (
    <span className="inline-flex items-center whitespace-nowrap rounded-full bg-white px-3 py-1 text-[12px] font-semibold text-muted">
      {children}
    </span>
  );
}
