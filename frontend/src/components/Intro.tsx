import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef } from "react";
import { EASE_IN_OUT, EASE_OUT } from "@/lib/motion";
import { Logo } from "./Logo";

export function Intro({ onDone }: { onDone: () => void }) {
  const reduced = useReducedMotion();
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);

  useEffect(() => {
    const timer = setTimeout(() => done.current(), reduced ? 600 : 3000);
    const onKey = () => done.current();
    window.addEventListener("keydown", onKey);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("keydown", onKey);
    };
  }, [reduced]);

  return (
    <motion.div
      className="fixed inset-0 z-[100] grid cursor-pointer place-items-center bg-brand text-white"
      onClick={() => done.current()}
      role="button"
      aria-label="Saltar animación de inicio"
      exit={{ opacity: 0, transition: { duration: 0.01, delay: reduced ? 0 : 0.4 } }}
    >
      <motion.div
        className="flex flex-col items-center"
        exit={
          reduced
            ? { opacity: 0 }
            : {
                opacity: 0,
                y: -24,
                scale: 0.96,
                filter: "blur(6px)",
                transition: { duration: 0.4, ease: EASE_OUT },
              }
        }
      >
        <Logo animated className="w-[min(78vw,440px)]" />
        <motion.span
          className="mt-10 block h-[3px] w-24 origin-center rounded-full bg-[#FFC20E]"
          initial={{ scaleX: reduced ? 1 : 0 }}
          animate={{ scaleX: 1 }}
          transition={{ duration: 0.6, ease: EASE_IN_OUT, delay: reduced ? 0 : 2.0 }}
        />
        <motion.p
          className="mt-5 text-[15px] font-medium tracking-[0.02em] text-white/90"
          initial={{ opacity: 0, y: reduced ? 0 : 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: EASE_OUT, delay: reduced ? 0 : 2.2 }}
        >
          Cuota Clima · cronogramas que siguen la temporada
        </motion.p>
      </motion.div>
      <motion.p
        className="absolute bottom-8 text-[12px] text-white/70"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: reduced ? 0 : 1, duration: 0.6 }}
      >
        Toca o presiona una tecla para continuar
      </motion.p>
    </motion.div>
  );
}
