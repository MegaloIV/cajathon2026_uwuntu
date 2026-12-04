import { motion } from "motion/react";
import { LogOut } from "lucide-react";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { cx } from "@/lib/cx";
import { initials } from "@/lib/format";
import { Logo } from "../Logo";
import { MODULES, type ModuleId } from "./modules";
import { RailCorner } from "./RailCorner";

type RailProps = { current: ModuleId; onSelect: (id: ModuleId) => void };

export function Rail({ current, onSelect }: RailProps) {
  const { user, signOut } = useAuth();
  const modules = MODULES.filter((m) => !m.managerOnly || isManager(user?.role));
  return (
    <aside className="fixed inset-x-0 bottom-0 z-30 flex h-[68px] items-center px-1 text-white md:sticky md:top-0 md:h-dvh md:w-[108px] md:shrink-0 md:flex-col md:px-0 md:py-7">
      <Logo symbolOnly className="hidden w-[52px] md:block" />
      <nav aria-label="Módulos" className="flex w-full gap-1 md:mt-14 md:flex-col md:gap-3">
        {modules.map((module) => {
          const active = current === module.id;
          const Icon = module.icon;
          return (
            <button
              key={module.id}
              type="button"
              onClick={() => onSelect(module.id)}
              aria-current={active ? "page" : undefined}
              className={cx(
                "group relative flex h-[58px] min-w-0 flex-1 flex-col items-center justify-center gap-0.5 text-[10.5px] font-semibold transition-colors md:h-[78px] md:w-full md:flex-none md:gap-1.5 md:pl-3 md:text-[12px]",
                active ? "text-brand" : "text-white/85 hover:text-white",
              )}
            >
              {active && (
                <motion.span
                  layoutId="rail-active"
                  layout="position"
                  className="absolute inset-0 rounded-[22px] bg-hoja md:-right-1.5 md:left-3 md:rounded-l-[28px] md:rounded-r-none"
                  transition={{ type: "spring", duration: 0.55, bounce: 0.18 }}
                >
                  <RailCorner />
                  <RailCorner bottom />
                </motion.span>
              )}
              <span
                className={cx(
                  "relative grid h-10 w-10 place-items-center rounded-full transition-colors",
                  !active && "group-hover:bg-white/10",
                )}
              >
                <Icon size={19} />
              </span>
              <span className="relative max-md:max-w-full max-md:truncate">{module.name}</span>
            </button>
          );
        })}
      </nav>
      <div className="mt-auto hidden flex-col items-center gap-3 md:flex">
        <button
          type="button"
          onClick={() => void signOut()}
          title="Cerrar sesión"
          aria-label="Cerrar sesión"
          className="pressable grid h-11 w-11 place-items-center rounded-full text-white/85 hover:bg-white/10 hover:text-white"
        >
          <LogOut size={19} />
        </button>
        {user && (
          <span
            className="grid h-12 w-12 place-items-center rounded-full bg-white font-display text-[15px] font-bold text-brand"
            title={user.name}
          >
            {initials(user.name)}
          </span>
        )}
      </div>
    </aside>
  );
}
