import { motion, useReducedMotion } from "motion/react";
import { cx } from "@/lib/cx";
import { smoothPath, type Point } from "@/lib/curve";
import { EASE_IN_OUT, EASE_OUT } from "@/lib/motion";

type WaveProps = {
  values: number[];
  height?: number;
  color?: string;
  fill?: string;
  strokeWidth?: number;
  labels?: string[];
  highlight?: number[];
  className?: string;
  delay?: number;
};

export function Wave({
  values,
  height = 120,
  color = "var(--brand)",
  fill,
  strokeWidth = 3,
  labels,
  highlight,
  className = "",
  delay = 0,
}: WaveProps) {
  const reduced = useReducedMotion();
  const width = 1000;
  const pad = 10;
  const labelSpace = labels ? 18 : 0;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const points = values.map((v, i): Point => [
    values.length === 1 ? width / 2 : (i / (values.length - 1)) * width,
    pad + (1 - (v - min) / (max - min || 1)) * (height - pad * 2 - labelSpace),
  ]);
  const d = smoothPath(points);
  const base = height - labelSpace;
  return (
    <div className={cx("relative w-full", className)} style={{ height }}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
        className="absolute inset-0 h-full w-full overflow-visible"
        aria-hidden
      >
        {fill && (
          <motion.path
            d={`${d} L${width},${base} L0,${base} Z`}
            fill={fill}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.8, delay: delay + 0.3 }}
          />
        )}
        <motion.path
          d={d}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
          initial={{ pathLength: reduced ? 1 : 0 }}
          animate={{ pathLength: 1, d }}
          transition={{
            pathLength: { duration: 1.1, ease: EASE_IN_OUT, delay },
            d: { duration: 0.6, ease: EASE_OUT },
          }}
        />
      </svg>
      {points.map(
        ([x, y], i) =>
          highlight?.includes(i) && (
            <span
              key={i}
              className="absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] bg-white transition-[top] duration-500"
              style={{ left: `${(x / width) * 100}%`, top: y, borderColor: color }}
            />
          ),
      )}
      {labels && (
        <div className="absolute inset-x-0 bottom-0 flex justify-between text-[11.5px] font-medium opacity-80">
          {labels.map((label, i) => (
            <span key={i} className="flex w-0 justify-center whitespace-nowrap text-center">
              {label}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
