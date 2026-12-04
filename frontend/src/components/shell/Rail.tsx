import { motion } from "motion/react";
import { LogOut } from "lucide-react";
import { isManager } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { cx } from "@/lib/cx";
import { initials } from "@/lib/format";
import { CrediflowLogo } from "../CrediflowLogo";
import { MODULES, type ModuleId } from "./modules";
import { RailCorner } from "./RailCorner";

type RailProps = { current: ModuleId; onSelect: (id: ModuleId) => void };

/** Nombre del módulo: aparece a la derecha del icono al pasar el cursor o al enfocar con teclado. */
function RailTooltip({ children }: { children: string }) {
  return (
    <span
      aria-hidden
      className={cx(
        "pointer-events-none absolute left-full top-1/2 z-40 ml-3 hidden -translate-y-1/2 -translate-x-1 whitespace-nowrap rounded-full bg-ink px-3.5 py-1.5 text-[12.5px] font-semibold text-white opacity-0 shadow-[0_8px_20px_-8px_rgba(20,10,10,0.45)] md:block",
        "transition-[opacity,transform] duration-150 ease-out",
        "group-hover:translate-x-0 group-hover:opacity-100 group-hover:delay-75 group-focus-visible:translate-x-0 group-focus-visible:opacity-100",
      )}
    >
      {children}
    </span>
  );
}

export function Rail({ current, onSelect }: RailProps) {
  const { user, signOut } = useAuth();
  const modules = MODULES.filter((m) => !m.managerOnly || isManager(user?.role));
  return (
    <aside className="no-print fixed inset-x-0 bottom-0 z-30 flex h-[68px] items-center bg-brand px-1 pb-[env(safe-area-inset-bottom)] text-white md:sticky md:bg-transparent md:pb-7 md:top-0 md:h-dvh md:w-[104px] md:shrink-0 md:flex-col md:px-0 md:py-7">
      <CrediflowLogo
        variant="icon"
        tone="onRed"
        animated
        delay={0.2}
        className="hidden h-[50px] w-[50px] shrink-0 md:block"
      />
      <nav aria-label="Módulos" className="flex w-full gap-1 md:mt-12 md:flex-col md:gap-2">
        {modules.map((module) => {
          const active = current === module.id;
          const Icon = module.icon;
          return (
            <button
              key={module.id}
              type="button"
              onClick={() => onSelect(module.id)}
              aria-current={active ? "page" : undefined}
              aria-label={module.name}
              className={cx(
                "group relative flex h-[58px] min-w-0 flex-1 flex-col items-center justify-center gap-0.5 text-[10.5px] font-semibold outline-none transition-colors md:h-[78px] md:w-full md:flex-none md:gap-1 md:pl-3 md:text-[12px]",
                active ? "text-brand" : "text-white/85 hover:text-white",
              )}
            >
              {active && (
                <motion.span
                  layoutId="rail-active"
                  layout="position"
                  className="absolute inset-0 rounded-[22px] bg-hoja md:-right-1.5 md:left-3 md:rounded-l-[26px] md:rounded-r-none"
                  transition={{ type: "spring", duration: 0.55, bounce: 0.18 }}
                >
                  <RailCorner />
                  <RailCorner bottom />
                </motion.span>
              )}
              {/* En escritorio: solo el icono, grande y centrado; al pasar el cursor se
                  achica, sube y deja ver el nombre debajo. */}
              <span
                className={cx(
                  "relative grid h-10 w-10 place-items-center rounded-full transition-[transform,background-color] duration-300 ease-[cubic-bezier(0.23,1,0.32,1)]",
                  "md:translate-y-[10px] md:scale-[1.3] md:group-hover:translate-y-0 md:group-hover:scale-100 md:group-focus-visible:translate-y-0 md:group-focus-visible:scale-100",
                  !active && "md:group-focus-visible:bg-white/15",
                )}
              >
                <Icon size={20} strokeWidth={active ? 2.3 : 2} />
              </span>
              <span
                className={cx(
                  "relative max-w-full truncate",
                  "md:translate-y-1.5 md:opacity-0 md:transition-[opacity,transform] md:duration-200 md:ease-out",
                  "md:group-hover:translate-y-0 md:group-hover:opacity-100 md:group-hover:delay-75 md:group-focus-visible:translate-y-0 md:group-focus-visible:opacity-100",
                )}
              >
                {module.name}
              </span>
            </button>
          );
        })}
      </nav>
      <div className="mt-auto hidden flex-col items-center gap-3 md:flex">
        <button
          type="button"
          onClick={() => void signOut()}
          aria-label="Cerrar sesión"
          className="pressable group relative grid h-11 w-11 place-items-center rounded-full text-white/85 outline-none hover:bg-white/10 hover:text-white focus-visible:bg-white/15"
        >
          <LogOut size={19} />
          <RailTooltip>Cerrar sesión</RailTooltip>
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
