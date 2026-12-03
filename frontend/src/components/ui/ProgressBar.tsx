import { motion } from "motion/react";

type ProgressBarProps = { value: number; color?: string; height?: number; delay?: number };

export function ProgressBar({
  value,
  color = "var(--brand)",
  height = 10,
  delay = 0,
}: ProgressBarProps) {
  const width = Math.max(0, Math.min(1, value));
  return (
    <div className="relative w-full overflow-hidden rounded-full bg-sunken" style={{ height }}>
      <motion.div
        className="h-full origin-left rounded-full"
        style={{ background: color }}
        initial={{ scaleX: 0 }}
        animate={{ scaleX: width }}
        transition={{ type: "spring", duration: 0.9, bounce: 0.12, delay }}
      />
    </div>
  );
}
