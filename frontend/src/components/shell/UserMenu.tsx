import { AnimatePresence, motion } from "motion/react";
import { LogOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { isManager, ROLE_LABEL } from "@/features/auth/roleLabel";
import { useAuth } from "@/features/auth/useAuth";
import { initials } from "@/lib/format";
import { EASE_OUT } from "@/lib/motion";

export function UserMenu() {
  const { user, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!user) return null;
  // Gerente regional: su región; gerente de negocios: todas. Al asesor no se le muestra.
  const region = user.region
    ? `Región ${user.region}`
    : isManager(user.role)
      ? "Todas las regiones"
      : null;
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="pressable flex items-center gap-3 rounded-full bg-white py-1.5 pl-1.5 pr-1.5 shadow-[0_1px_2px_rgba(60,20,10,0.05)] sm:pr-5 hover:bg-white/80"
      >
        <span className="grid h-9 w-9 place-items-center rounded-full bg-brand-soft font-display text-[13px] font-bold text-brand-ink">
          {initials(user.name)}
        </span>
        <span className="hidden text-left leading-tight sm:block">
          <span className="block text-[13.5px] font-semibold">{user.name}</span>
          <span className="block text-[12px] text-muted">{ROLE_LABEL[user.role]}</span>
        </span>
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            role="menu"
            className="absolute right-0 top-[calc(100%+8px)] z-40 w-full min-w-[200px] origin-top rounded-[24px] bg-white p-2 shadow-[0_18px_40px_-16px_rgba(60,20,10,0.3)]"
            initial={{ opacity: 0, scale: 0.96, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, transition: { duration: 0.12 } }}
            transition={{ duration: 0.2, ease: EASE_OUT }}
          >
            {(user.agency || region) && (
              <div className="space-y-0.5 px-4 pb-2 pt-3 text-[12.5px] text-muted">
                {user.agency && <p>{user.agency}</p>}
                {region && <p>{region}</p>}
              </div>
            )}
            <button
              type="button"
              role="menuitem"
              onClick={() => void signOut()}
              className="flex w-full items-center gap-2.5 rounded-full px-4 py-3 text-left text-[14px] font-medium hover:bg-sunken"
            >
              <LogOut size={16} className="text-muted" /> Cerrar sesión
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
