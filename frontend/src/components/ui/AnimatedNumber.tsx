import {
  animate,
  motion,
  useInView,
  useMotionValue,
  useReducedMotion,
  useTransform,
} from "motion/react";
import { useEffect, useRef } from "react";
import { cx } from "@/lib/cx";
import { EASE_OUT } from "@/lib/motion";

type AnimatedNumberProps = {
  value: number;
  format?: (value: number) => string;
  className?: string;
};

export function AnimatedNumber({
  value,
  format = (n) => String(Math.round(n)),
  className = "",
}: AnimatedNumberProps) {
  const reduced = useReducedMotion();
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const motionValue = useMotionValue(reduced ? value : 0);
  const text = useTransform(motionValue, (v) => format(v));
  useEffect(() => {
    if (!inView) return;
    if (reduced) {
      motionValue.set(value);
      return;
    }
    const controls = animate(motionValue, value, { duration: 0.9, ease: EASE_OUT });
    return () => controls.stop();
  }, [value, inView, reduced, motionValue]);
  return (
    <motion.span ref={ref} className={cx("tnum", className)}>
      {text}
    </motion.span>
  );
}
