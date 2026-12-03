import { motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import { CAJA_TRUJILLO_LOGO as LOGO } from "@/lib/cajaTrujilloLogo";
import { EASE_IN_OUT, EASE_OUT } from "@/lib/motion";

type Box = { x: number; y: number; w: number; h: number };
type LogoProps = { animated?: boolean; ink?: string; className?: string; symbolOnly?: boolean };

const rect = (box: Box) => ({ x: box.x, y: box.y, width: box.w, height: box.h });

export function Logo({
  animated = false,
  ink = "#fff",
  className = "",
  symbolOnly = false,
}: LogoProps) {
  const reduced = useReducedMotion();
  const id = useId().replace(/:/g, "");
  const animate = animated && !reduced;
  const { dot, body, stroke, yellow, boxes } = LOGO;

  const word = (key: "caja" | "trujillo", delay: number) => (
    <g clipPath={`url(#${id}-${key})`}>
      <defs>
        <clipPath id={`${id}-${key}`}>
          <motion.rect
            {...rect(boxes[key])}
            initial={{ scaleX: animate ? 0 : 1 }}
            animate={{ scaleX: 1 }}
            transition={{ duration: 0.6, ease: EASE_IN_OUT, delay }}
            style={{ transformBox: "fill-box", transformOrigin: "left center" }}
          />
        </clipPath>
      </defs>
      <motion.path
        d={LOGO[key]}
        fill={ink}
        fillRule="evenodd"
        initial={{ x: animate ? -36 : 0 }}
        animate={{ x: 0 }}
        transition={{ duration: 0.7, ease: EASE_OUT, delay }}
      />
    </g>
  );

  const symbol = boxes.symbol;
  return (
    <svg
      viewBox={symbolOnly ? `${symbol.x} ${symbol.y} ${symbol.w} ${symbol.h}` : LOGO.viewBox}
      className={className}
      role="img"
      aria-label="Caja Trujillo"
    >
      <defs>
        <clipPath id={`${id}-stroke`}>
          <motion.rect
            {...rect(boxes.stroke)}
            initial={{ scaleX: animate ? 0 : 1 }}
            animate={{ scaleX: 1 }}
            transition={{ duration: 0.55, ease: EASE_IN_OUT, delay: 0.8 }}
            style={{ transformBox: "fill-box", transformOrigin: "left center" }}
          />
        </clipPath>
      </defs>
      <motion.path
        d={body}
        fill={ink}
        fillRule="evenodd"
        initial={{ scaleY: animate ? 0 : 1, opacity: animate ? 0 : 1 }}
        animate={{ scaleY: 1, opacity: 1 }}
        transition={{ duration: 0.55, ease: EASE_OUT }}
        style={{ transformBox: "fill-box", transformOrigin: "50% 100%" }}
      />
      <motion.circle
        cx={dot.cx}
        cy={dot.cy}
        r={dot.r}
        fill={yellow}
        initial={{ y: animate ? -420 : 0, opacity: animate ? 0 : 1 }}
        animate={{ y: 0, opacity: 1 }}
        transition={
          animate
            ? { type: "spring", stiffness: 380, damping: 15, mass: 0.9, delay: 0.45 }
            : { duration: 0 }
        }
      />
      <path d={stroke} fill={yellow} fillRule="evenodd" clipPath={`url(#${id}-stroke)`} />
      {!symbolOnly && word("caja", 1.05)}
      {!symbolOnly && word("trujillo", 1.2)}
    </svg>
  );
}
