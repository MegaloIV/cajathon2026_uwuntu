import { motion, useReducedMotion } from "motion/react";
import type { ReactNode } from "react";
import { EASE_OUT } from "@/lib/motion";

type RevealProps = { children: ReactNode; index?: number; className?: string };

export function Reveal({ children, index = 0, className = "" }: RevealProps) {
  const reduced = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: reduced ? 0 : 14, filter: reduced ? "none" : "blur(6px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      transition={{ duration: 0.55, ease: EASE_OUT, delay: Math.min(index, 10) * 0.06 }}
    >
      {children}
    </motion.div>
  );
}
