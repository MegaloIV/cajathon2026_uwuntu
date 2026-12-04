import { EnfenChip } from "@/features/enfen/EnfenChip";
import { UserMenu } from "./UserMenu";

export function TopBar({ title }: { title: string }) {
  return (
    <header className="no-print relative flex items-center gap-3 px-4 pb-2 pt-5 sm:gap-4 sm:px-8 md:pt-7 lg:px-10">
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-medium text-muted">Crediflow · Caja Trujillo</p>
        <p className="font-display text-[22px] font-bold tracking-[-0.015em]">{title}</p>
      </div>
      <EnfenChip />
      <UserMenu />
    </header>
  );
}
