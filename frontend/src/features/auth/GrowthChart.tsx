import { AnimatePresence, motion, useReducedMotion, type TargetAndTransition } from "motion/react";
import { useEffect, useState } from "react";
import { smoothPath, type Point } from "@/lib/curve";
import { EASE_IN_OUT, EASE_OUT } from "@/lib/motion";

const W = 460;
const H = 160;
const BASE = 150;
const BAR = 24;
/** Alturas que solo suben (con algún respiro) para que la tendencia se lea sola. */
const HEIGHTS = [26, 38, 34, 52, 60, 56, 78, 90, 104, 128];
const STEP = (W - BAR) / (HEIGHTS.length - 1);
const CYCLE_MS = 4800;
const YELLOW = "#FFC20E";

const bars = HEIGHTS.map((h, i) => ({ x: i * STEP, h }));
const points: Point[] = bars.map(({ x, h }) => [x + BAR / 2, BASE - h - 12]);
const line = smoothPath(points);
const last = points[points.length - 1];

function Cycle({ still }: { still: boolean }) {
  const from = (props: TargetAndTransition) => (still ? false : props);
  return (
    <motion.g exit={{ opacity: 0, y: -10, transition: { duration: 0.45, ease: EASE_OUT } }}>
      {bars.map(({ x, h }, i) => (
        <motion.rect
          key={i}
          x={x}
          y={BASE - h}
          width={BAR}
          height={h}
          rx={8}
          fill="#fff"
          fillOpacity={i === bars.length - 1 ? 0.42 : 0.2}
          initial={from({ scaleY: 0 })}
          animate={{ scaleY: 1 }}
          transition={{ type: "spring", duration: 0.7, bounce: 0.2, delay: 0.1 + i * 0.07 }}
          style={{ transformBox: "fill-box", transformOrigin: "50% 100%" }}
        />
      ))}
      <motion.path
        d={line}
        fill="none"
        stroke="#fff"
        strokeWidth={3.5}
        strokeLinecap="round"
        initial={from({ pathLength: 0 })}
        animate={{ pathLength: 1 }}
        transition={{ duration: 1.5, ease: EASE_IN_OUT, delay: 0.45 }}
      />
      {points.map(([x, y], i) => (
        <motion.circle
          key={i}
          cx={x}
          cy={y}
          r={i === points.length - 1 ? 7 : 3.5}
          fill={i === points.length - 1 ? YELLOW : "#fff"}
          initial={from({ scale: 0 })}
          animate={{ scale: 1 }}
          transition={{
            type: "spring",
            stiffness: 420,
            damping: 14,
            delay: 0.45 + (1.5 * (i + 0.5)) / points.length,
          }}
          style={{ transformBox: "fill-box", transformOrigin: "center" }}
        />
      ))}
      {/* Halo del último punto: la cifra que acaba de subir. */}
      {!still && (
        <motion.circle
          cx={last[0]}
          cy={last[1]}
          r={7}
          fill="none"
          stroke={YELLOW}
          strokeWidth={2}
          initial={{ scale: 1, opacity: 0 }}
          animate={{ scale: [1, 1, 2.6], opacity: [0, 0.9, 0] }}
          transition={{
            duration: 1.1,
            times: [0, 0.02, 1],
            ease: EASE_OUT,
            delay: 2.05,
            repeat: 1,
            repeatDelay: 0.3,
          }}
          style={{ transformBox: "fill-box", transformOrigin: "center" }}
        />
      )}
    </motion.g>
  );
}

/** Gráfico de barras y línea que siempre sube; se redibuja en bucle mientras se ve el login. */
export function GrowthChart({ delay = 0, className = "" }: { delay?: number; className?: string }) {
  const reduced = useReducedMotion();
  const [cycle, setCycle] = useState(0);
  const [started, setStarted] = useState(false);

  useEffect(() => {
    if (reduced) return;
    const start = setTimeout(() => setStarted(true), delay * 1000);
    return () => clearTimeout(start);
  }, [delay, reduced]);

  useEffect(() => {
    if (!started) return;
    const timer = setInterval(() => setCycle((n) => n + 1), CYCLE_MS);
    return () => clearInterval(timer);
  }, [started]);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={className} aria-hidden>
      <line
        x1={0}
        x2={W}
        y1={BASE + 0.5}
        y2={BASE + 0.5}
        stroke="#fff"
        strokeOpacity={0.25}
        strokeWidth={1}
      />
      <AnimatePresence mode="wait">
        {(reduced || started) && <Cycle key={cycle} still={Boolean(reduced)} />}
      </AnimatePresence>
    </svg>
  );
}
