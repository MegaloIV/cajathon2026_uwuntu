import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import { useEffect, useId, useRef } from "react";
import { smoothPath, type Point } from "@/lib/curve";
import { CREDIFLOW } from "@/lib/crediflowLogo";
import { EASE_IN_OUT, EASE_OUT } from "@/lib/motion";

/*
 * Transición al iniciar sesión, sobre el rojo de la marca:
 *   1. el gráfico sube (barras, línea y puntos) hasta su cima, marcada con el punto amarillo;
 *   2. el gráfico se va y el punto amarillo salta a la izquierda, al hueco de la «C»;
 *   3. el logo de Crediflow aparece en un barrido de izquierda a derecha desde ese punto.
 * Todo vive en un mismo SVG para que el punto llegue exacto al sol del logo.
 */

const { icon, word } = CREDIFLOW;
const RED = "#E81F0E";
const YELLOW = "#FFC20E";

const W = word.width; // 1156: el logo ocupa todo el ancho de la escena
const H = 620;
const LOGO_Y = 210; // el logo (200 de alto) queda al centro de la escena
const ICON_SCALE = word.height / icon.size;
const SUN = {
  x: icon.sun.cx * ICON_SCALE,
  y: LOGO_Y + icon.sun.cy * ICON_SCALE,
  r: icon.sun.r * ICON_SCALE,
};

// Gráfico: diez barras que solo suben, centradas bajo el logo.
const BASE = 560;
const BAR = 44;
const HEIGHTS = [60, 92, 82, 130, 152, 140, 196, 226, 262, 318];
const LEFT = 190;
const STEP = (W - 2 * LEFT - BAR) / (HEIGHTS.length - 1);
const bars = HEIGHTS.map((h, i) => ({ x: LEFT + i * STEP, h }));
const points: Point[] = bars.map(({ x, h }) => [x + BAR / 2, BASE - h - 22]);
const line = smoothPath(points);
const peak = points[points.length - 1];

// Tiempos (s)
const T = {
  bars: 0.15,
  line: 0.5,
  lineDur: 1.2,
  peak: 1.75,
  chartOut: 2.15,
  jump: 2.2,
  jumpDur: 0.85,
  wipe: 2.95,
  wipeDur: 0.9,
  done: 4.35,
};

/** Altura que sube el punto sobre la recta entre la cima y el sol, en unidades de la escena. */
const ARC = 170;

/**
 * El punto amarillo hace un tiro parabólico: x avanza parejo y y sigue una parábola
 * (y = recta − 4·ARC·t·(1 − t)), así sube, se frena arriba y cae justo en el hueco de la «C».
 */
function JumpingSun() {
  const t = useMotionValue(0);
  const cx = useTransform(t, (v) => peak[0] + (SUN.x - peak[0]) * v);
  const cy = useTransform(t, (v) => peak[1] + (SUN.y - peak[1]) * v - 4 * ARC * v * (1 - v));

  useEffect(() => {
    const flight = animate(t, 1, { duration: T.jumpDur, delay: T.jump, ease: "linear" });
    return () => flight.stop();
  }, [t]);

  return (
    <motion.circle
      cx={cx}
      cy={cy}
      r={SUN.r}
      fill={YELLOW}
      initial={{ scale: 0 }}
      animate={{ scale: 1 }}
      transition={{ type: "spring", stiffness: 420, damping: 14, delay: T.peak }}
      style={{ transformBox: "fill-box", transformOrigin: "center" }}
    />
  );
}

type WelcomeTransitionProps = { onDone: () => void };

export function WelcomeTransition({ onDone }: WelcomeTransitionProps) {
  const reduced = useReducedMotion();
  const id = useId().replace(/:/g, "");
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);

  useEffect(() => {
    const timer = setTimeout(() => done.current(), (reduced ? 0.7 : T.done) * 1000);
    return () => clearTimeout(timer);
  }, [reduced]);

  const letters = [
    ...word.credi.map((g) => ({ ...g, fill: "#fff" })),
    ...word.flow.map((g) => ({ ...g, fill: YELLOW })),
  ];

  return (
    <motion.div
      className="fixed inset-0 z-[100] grid cursor-pointer place-items-center bg-brand"
      onClick={() => done.current()}
      role="status"
      aria-label="Ingresando a Crediflow"
      exit={{ opacity: 0, transition: { duration: 0.45, ease: EASE_OUT } }}
    >
      <motion.svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-[min(86vw,760px)]"
        aria-hidden
        exit={reduced ? undefined : { scale: 0.96, y: -16, transition: { duration: 0.45 } }}
      >
        <defs>
          <clipPath id={`${id}-wipe`}>
            <motion.rect
              x={0}
              y={LOGO_Y - 10}
              width={W}
              height={word.height + 20}
              initial={{ width: reduced ? W : 0 }}
              animate={{ width: W }}
              transition={{ duration: T.wipeDur, ease: EASE_IN_OUT, delay: T.wipe }}
            />
          </clipPath>
        </defs>

        {/* 1. El gráfico que sube */}
        {!reduced && (
          <motion.g
            initial={{ opacity: 1, y: 0 }}
            animate={{ opacity: 0, y: 36 }}
            transition={{ duration: 0.5, ease: EASE_OUT, delay: T.chartOut }}
          >
            <line
              x1={LEFT - 30}
              x2={W - LEFT + 30}
              y1={BASE}
              y2={BASE}
              stroke="#fff"
              strokeOpacity={0.25}
              strokeWidth={2}
            />
            {bars.map(({ x, h }, i) => (
              <motion.rect
                key={i}
                x={x}
                y={BASE - h}
                width={BAR}
                height={h}
                rx={13}
                fill="#fff"
                fillOpacity={i === bars.length - 1 ? 0.42 : 0.2}
                initial={{ scaleY: 0 }}
                animate={{ scaleY: 1 }}
                transition={{
                  type: "spring",
                  duration: 0.7,
                  bounce: 0.2,
                  delay: T.bars + i * 0.07,
                }}
                style={{ transformBox: "fill-box", transformOrigin: "50% 100%" }}
              />
            ))}
            <motion.path
              d={line}
              fill="none"
              stroke="#fff"
              strokeWidth={6}
              strokeLinecap="round"
              initial={{ pathLength: 0 }}
              animate={{ pathLength: 1 }}
              transition={{ duration: T.lineDur, ease: EASE_IN_OUT, delay: T.line }}
            />
            {points.slice(0, -1).map(([x, y], i) => (
              <motion.circle
                key={i}
                cx={x}
                cy={y}
                r={6}
                fill="#fff"
                initial={{ scale: 0 }}
                animate={{ scale: 1 }}
                transition={{
                  type: "spring",
                  stiffness: 420,
                  damping: 14,
                  delay: T.line + (T.lineDur * (i + 0.5)) / points.length,
                }}
                style={{ transformBox: "fill-box", transformOrigin: "center" }}
              />
            ))}
          </motion.g>
        )}

        {/* 3. El logo, en barrido de izquierda a derecha desde el punto */}
        <g clipPath={`url(#${id}-wipe)`}>
          <g transform={`translate(0 ${LOGO_Y}) scale(${ICON_SCALE})`}>
            <rect width={icon.size} height={icon.size} rx={icon.radius} fill="#fff" />
            <path
              d={icon.c}
              fill="none"
              stroke={RED}
              strokeWidth={icon.stroke}
              strokeLinecap="round"
            />
          </g>
          <g transform={`translate(0 ${LOGO_Y})`}>
            {letters.map((g, i) => (
              <path key={i} d={g.d} fill={g.fill} />
            ))}
          </g>
        </g>

        {/* 2. El punto amarillo: cima del gráfico → sol de la «C» */}
        {reduced ? (
          <circle cx={SUN.x} cy={SUN.y} r={SUN.r} fill={YELLOW} />
        ) : (
          <>
            <JumpingSun />
            {/* Halos: uno en la cima y otro cuando conecta con la «C» */}
            {[
              { x: peak[0], y: peak[1], at: T.peak + 0.15 },
              { x: SUN.x, y: SUN.y, at: T.jump + T.jumpDur - 0.05 },
            ].map((halo, i) => (
              <motion.circle
                key={i}
                cx={halo.x}
                cy={halo.y}
                r={SUN.r}
                fill="none"
                stroke={YELLOW}
                strokeWidth={4}
                initial={{ scale: 1, opacity: 0 }}
                animate={{ scale: [1, 1, 2.8], opacity: [0, 0.9, 0] }}
                transition={{ duration: 0.9, times: [0, 0.02, 1], ease: EASE_OUT, delay: halo.at }}
                style={{ transformBox: "fill-box", transformOrigin: "center" }}
              />
            ))}
          </>
        )}
      </motion.svg>
    </motion.div>
  );
}
