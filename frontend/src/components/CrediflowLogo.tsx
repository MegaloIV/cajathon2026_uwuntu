import { motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import { CREDIFLOW } from "@/lib/crediflowLogo";
import { EASE_IN_OUT, EASE_OUT } from "@/lib/motion";

type Tone = "onWhite" | "onRed";

type CrediflowLogoProps = {
  /** `icon`: solo el ícono; `full`: ícono y «crediflow». */
  variant?: "icon" | "full";
  /** Fondo sobre el que va: cambia los colores como en docs/marca. */
  tone?: Tone;
  /** Anima la entrada: el ícono aparece, la «C» se dibuja, sale el sol y suben las letras. */
  animated?: boolean;
  /** Tras la entrada, el sol late despacio. */
  alive?: boolean;
  /** Retraso de toda la animación, en segundos. */
  delay?: number;
  className?: string;
};

const RED = "#E81F0E";
const YELLOW = "#FFC20E";
const INK = "#1D1D1F";

const COLORS: Record<Tone, { tile: string | null; mark: string; credi: string; flow: string }> = {
  onWhite: { tile: RED, mark: "#fff", credi: INK, flow: RED },
  onRed: { tile: "#fff", mark: RED, credi: "#fff", flow: YELLOW },
};

const { icon, word } = CREDIFLOW;

export function CrediflowLogo({
  variant = "full",
  tone = "onWhite",
  animated = false,
  alive = false,
  delay = 0,
  className = "",
}: CrediflowLogoProps) {
  const reduced = useReducedMotion();
  const id = useId().replace(/:/g, "");
  const animate = animated && !reduced;
  const full = variant === "full";
  // El ícono suelto sobre rojo (el del riel) va sin cuadrado: «C» blanca y sol amarillo.
  const colors =
    tone === "onRed" && !full ? { ...COLORS.onRed, tile: null, mark: "#fff" } : COLORS[tone];
  const at = (t: number) => delay + t;
  const letters = [
    ...word.credi.map((g) => ({ ...g, fill: colors.credi })),
    ...word.flow.map((g) => ({ ...g, fill: colors.flow })),
  ];

  const mark = (
    <>
      {colors.tile && (
        <motion.rect
          width={icon.size}
          height={icon.size}
          rx={icon.radius}
          fill={colors.tile}
          initial={animate ? { scale: 0.55, opacity: 0, rotate: -12 } : false}
          animate={{ scale: 1, opacity: 1, rotate: 0 }}
          transition={{ type: "spring", duration: 0.7, bounce: 0.32, delay: at(0) }}
          style={{ transformBox: "fill-box", transformOrigin: "center" }}
        />
      )}
      <motion.path
        d={icon.c}
        fill="none"
        stroke={colors.mark}
        strokeWidth={icon.stroke}
        strokeLinecap="round"
        initial={animate ? { pathLength: 0, opacity: 0 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{
          pathLength: { duration: 0.75, ease: EASE_IN_OUT, delay: at(0.25) },
          opacity: { duration: 0.01, delay: at(0.25) },
        }}
      />
      {/* El sol de la temporada: entra con rebote en la abertura de la «C» y, si `alive`, late. */}
      <motion.g
        initial={animate ? { scale: 0, opacity: 0 } : false}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ type: "spring", stiffness: 420, damping: 13, delay: at(0.85) }}
        style={{ transformBox: "fill-box", transformOrigin: "center" }}
      >
        <motion.circle
          cx={icon.sun.cx}
          cy={icon.sun.cy}
          r={icon.sun.r}
          fill={YELLOW}
          animate={alive && !reduced ? { scale: [1, 1.14, 1] } : undefined}
          transition={{
            duration: 2.4,
            ease: "easeInOut",
            repeat: Infinity,
            repeatDelay: 1.2,
            delay: at(animate ? 1.8 : 0.6),
          }}
          style={{ transformBox: "fill-box", transformOrigin: "center" }}
        />
      </motion.g>
    </>
  );

  if (!full) {
    return (
      <svg
        viewBox={`0 0 ${icon.size} ${icon.size}`}
        className={className}
        role="img"
        aria-label="Crediflow"
      >
        {mark}
      </svg>
    );
  }

  return (
    <svg
      viewBox={`0 0 ${word.width} ${word.height}`}
      className={className}
      role="img"
      aria-label="Crediflow"
    >
      <defs>
        {/* Las letras suben desde la línea base, recortadas como si salieran de ella. */}
        <clipPath id={`${id}-text`}>
          <rect x={220} y={0} width={word.width - 220} height={176} />
        </clipPath>
      </defs>
      <g transform={`scale(${word.height / icon.size})`}>{mark}</g>
      <g clipPath={`url(#${id}-text)`}>
        {letters.map((g, i) => (
          <motion.path
            key={i}
            d={g.d}
            fill={g.fill}
            initial={animate ? { y: 160 } : false}
            animate={{ y: 0 }}
            transition={{ duration: 0.6, ease: EASE_OUT, delay: at(0.55 + i * 0.045) }}
          />
        ))}
      </g>
    </svg>
  );
}
