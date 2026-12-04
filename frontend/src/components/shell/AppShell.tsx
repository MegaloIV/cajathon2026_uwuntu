import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import type { ReactNode } from "react";
import { EnfenProvider } from "@/features/enfen/EnfenProvider";
import { EASE_OUT } from "@/lib/motion";
import { MODULES, type ModuleId } from "./modules";
import { Rail } from "./Rail";
import { TopBar } from "./TopBar";

type AppShellProps = { current: ModuleId; onSelect: (id: ModuleId) => void; children: ReactNode };

export function AppShell({ current, onSelect, children }: AppShellProps) {
  const reduced = useReducedMotion();
  const title = MODULES.find((m) => m.id === current)?.name ?? "";
  return (
    <EnfenProvider>
      <motion.div
        className="flex min-h-dvh bg-brand pb-[68px] md:pb-0"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0, transition: { duration: 0.25 } }}
        transition={{ duration: 0.4 }}
      >
        <Rail current={current} onSelect={onSelect} />
        <motion.div
          className="m-2 min-w-0 flex-1 rounded-[28px] bg-hoja md:my-3 md:ml-0 md:mr-3 md:rounded-[40px]"
          initial={{ x: reduced ? 0 : 40, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          transition={{ duration: 0.65, ease: EASE_OUT }}
        >
          <TopBar title={title} />
          <main className="mx-auto max-w-[1360px] px-4 pb-12 pt-3 sm:px-8 md:pb-16 md:pt-4 lg:px-10">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={current}
                initial={{ opacity: 0, y: reduced ? 0 : 14 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{
                  opacity: 0,
                  y: reduced ? 0 : -6,
                  transition: { duration: 0.18, ease: EASE_OUT },
                }}
                transition={{ duration: 0.45, ease: EASE_OUT, delay: 0.05 }}
              >
                {children}
              </motion.div>
            </AnimatePresence>
          </main>
        </motion.div>
      </motion.div>
    </EnfenProvider>
  );
}
