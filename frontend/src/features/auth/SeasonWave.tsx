import { motion, useReducedMotion } from "motion/react";
import { smoothPath, type Point } from "@/lib/curve";
import { EASE_IN_OUT } from "@/lib/motion";

const SEASON = [0.55, 0.5, 1.25, 1.35, 0.95, 0.6, 0.85, 0.95, 1, 1.1, 1.35, 1.45];
const MONTH_INITIALS = ["E", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"];

export function SeasonWave({ delay }: { delay: number }) {
  const reduced = useReducedMotion();
  const width = 520;
  const height = 150;
  const points = SEASON.map((v, i): Point => [
    10 + (i / 11) * (width - 20),
    height - 26 - ((v - 0.4) / 1.1) * (height - 46),
  ]);
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="w-full max-w-[520px] overflow-visible"
      aria-hidden
    >
      <motion.path
        d={smoothPath(points)}
        fill="none"
        stroke="#fff"
        strokeWidth={3}
        strokeLinecap="round"
        initial={{ pathLength: reduced ? 1 : 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 1.4, ease: EASE_IN_OUT, delay }}
      />
      {points.map(([x, y], i) => (
        <g key={i}>
          <motion.circle
            cx={x}
            cy={y}
            r={SEASON[i] > 1.2 ? 7 : 4}
            fill={SEASON[i] > 1.2 ? "#FFC20E" : "#fff"}
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            style={{ transformBox: "fill-box", transformOrigin: "center" }}
            transition={{
              type: "spring",
              duration: 0.5,
              bounce: 0.4,
              delay: delay + 0.2 + i * 0.09,
            }}
          />
          <text
            x={x}
            y={height - 2}
            textAnchor="middle"
            fill="rgba(255,255,255,0.8)"
            fontSize="12"
            fontWeight={600}
          >
            {MONTH_INITIALS[i]}
          </text>
        </g>
      ))}
    </svg>
  );
}
