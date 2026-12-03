import { motion } from "motion/react";
import { LogOut } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { cx } from "@/lib/cx";
import { initials } from "@/lib/format";
import { Logo } from "../Logo";
import { MODULES, type ModuleId } from "./modules";
import { RailCorner } from "./RailCorner";

type RailProps = { current: ModuleId; onSelect: (id: ModuleId) => void };

export function Rail({ current, onSelect }: RailProps) {
  const { user, signOut } = useAuth();
  return (
    <aside className="sticky top-0 z-30 flex h-dvh w-[108px] shrink-0 flex-col items-center py-7 text-white">
      <Logo symbolOnly className="w-[52px]" />
      <nav aria-label="Módulos" className="mt-14 flex w-full flex-col gap-3">
        {MODULES.map((module) => {
          const active = current === module.id;
          const Icon = module.icon;
          return (
            <button
              key={module.id}
              type="button"
              onClick={() => onSelect(module.id)}
              aria-current={active ? "page" : undefined}
              className={cx(
                "group relative flex h-[78px] w-full flex-col items-center justify-center gap-1.5 pl-3 text-[12px] font-semibold transition-colors",
                active ? "text-brand" : "text-white/85 hover:text-white",
              )}
            >
              {active && (
                <motion.span
                  layoutId="rail-active"
                  layout="position"
                  className="absolute inset-y-0 -right-1.5 left-3 rounded-l-[28px] bg-hoja"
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
              <span className="relative">{module.name}</span>
            </button>
          );
        })}
      </nav>
      <div className="mt-auto flex flex-col items-center gap-3">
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
