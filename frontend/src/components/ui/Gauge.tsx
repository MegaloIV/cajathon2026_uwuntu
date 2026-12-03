import { motion } from "motion/react";
import type { ReactNode } from "react";

type GaugeProps = {
  value: number;
  size?: number;
  thickness?: number;
  color?: string;
  track?: string;
  children?: ReactNode;
};

export function Gauge({
  value,
  size = 220,
  thickness = 18,
  color = "var(--brand)",
  track = "var(--sunken)",
  children,
}: GaugeProps) {
  const radius = (size - thickness) / 2;
  const center = size / 2;
  const point = (fraction: number) => {
    const angle = Math.PI * (1 - Math.max(0, Math.min(1, fraction)));
    return [center + radius * Math.cos(angle), center - radius * Math.sin(angle)];
  };
  const [x1, y1] = point(0);
  const [x2, y2] = point(1);
  const arc = `M${x1},${y1} A${radius},${radius} 0 0 1 ${x2},${y2}`;
  const height = size / 2 + thickness / 2;
  return (
    <div className="relative" style={{ width: size, height }}>
      <svg width={size} height={height} className="overflow-visible" aria-hidden>
        <path d={arc} fill="none" stroke={track} strokeWidth={thickness} strokeLinecap="round" />
        <motion.path
          d={arc}
          fill="none"
          stroke={color}
          strokeWidth={thickness}
          strokeLinecap="round"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: Math.max(0.001, Math.min(1, value)) }}
          transition={{ type: "spring", duration: 1, bounce: 0.1 }}
        />
      </svg>
      <div className="absolute inset-x-0 bottom-0 flex flex-col items-center">{children}</div>
    </div>
  );
}
