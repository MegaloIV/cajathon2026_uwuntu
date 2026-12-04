import { Minus, Plus, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type PointerEvent, type ReactNode } from "react";
import type { ZoneExposure } from "@/api/types";
import { cx } from "@/lib/cx";
import { formatPercent } from "@/lib/format";
import { loadDistrictShapes, type DistrictShape } from "./districtShapes";
import { RISK_COLOR, RISK_LABEL } from "./labels";

const W = 1000;
const PAD = 24;
const MAX_ZOOM = 12;

type View = { x: number; y: number; w: number; h: number };
type Projection = { project: (lon: number, lat: number) => [number, number]; height: number };

/** Equirrectangular corregida por el coseno de la latitud media: a esta escala basta. */
function makeProjection(shapes: DistrictShape[], zones: ZoneExposure[]): Projection {
  const coords = shapes.length
    ? shapes.flatMap((s) => s.polygons.flat(2))
    : zones.map((z) => z.geometry.coordinates as [number, number]);
  const lons = coords.map((c) => c[0]);
  const lats = coords.map((c) => c[1]);
  const [minLon, maxLon] = [Math.min(...lons), Math.max(...lons)];
  const [minLat, maxLat] = [Math.min(...lats), Math.max(...lats)];
  const k = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180);
  const scale = (W - 2 * PAD) / Math.max((maxLon - minLon) * k, 1e-6);
  return {
    project: (lon, lat) => [PAD + (lon - minLon) * k * scale, PAD + (maxLat - lat) * scale],
    height: (maxLat - minLat) * scale + 2 * PAD,
  };
}

function toPath(shape: DistrictShape, project: Projection["project"]): string {
  return shape.polygons
    .flatMap((polygon) =>
      polygon.map(
        (ring) =>
          "M" +
          ring
            .map(([lon, lat]) =>
              project(lon, lat)
                .map((v) => v.toFixed(1))
                .join(","),
            )
            .join("L") +
          "Z",
      ),
    )
    .join("");
}

type ExposureMapProps = {
  zones: ZoneExposure[];
  selected: string | null;
  onSelect: (zone: string) => void;
};

export function ExposureMap({ zones, selected, onSelect }: ExposureMapProps) {
  const [shapes, setShapes] = useState<DistrictShape[]>([]);
  const [shapesError, setShapesError] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    loadDistrictShapes()
      .then((s) => alive && setShapes(s))
      .catch(() => alive && setShapesError(true));
    return () => {
      alive = false;
    };
  }, []);

  const { project, height } = useMemo(() => makeProjection(shapes, zones), [shapes, zones]);
  const full = useMemo<View>(() => ({ x: 0, y: 0, w: W, h: height }), [height]);
  // La vista guarda la altura de la región con la que se hizo: si cambia (llegan los
  // límites), se vuelve a la región completa.
  const [saved, setSaved] = useState<{ h: number; v: View } | null>(null);
  const view = saved && saved.h === full.h ? saved.v : full;
  const setView = (next: View | ((v: View) => View)) =>
    setSaved((s) => {
      const current = s && s.h === full.h ? s.v : full;
      return { h: full.h, v: typeof next === "function" ? next(current) : next };
    });

  const byZone = useMemo(() => new Map(zones.map((z) => [z.properties.zone, z])), [zones]);
  const paths = useMemo(
    () => shapes.map((s) => ({ zone: s.zone, d: toPath(s, project) })),
    [shapes, project],
  );
  const maxShare = Math.max(...zones.map((z) => z.properties.pct_portfolio_exposed), 0.01);
  const dots = useMemo(
    () =>
      [...zones]
        .sort((a, b) => b.properties.pct_portfolio_exposed - a.properties.pct_portfolio_exposed)
        .map((z) => {
          const [x, y] = project(z.geometry.coordinates[0], z.geometry.coordinates[1]);
          return { zone: z, x, y };
        }),
    [zones, project],
  );

  // Zoom y arrastre sobre el viewBox
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; y: number; view: View; moved: boolean } | null>(null);
  const zoom = view.w / W; // < 1 cuando se acerca
  const unit = zoom * (W / 640); // ≈ unidades del viewBox por píxel en pantalla

  const zoomAt = (factor: number, cx: number, cy: number) =>
    setView((v) => {
      const w = Math.min(W, Math.max(W / MAX_ZOOM, v.w * factor));
      const h = (w / W) * full.h;
      const x = cx - ((cx - v.x) * w) / v.w;
      const y = cy - ((cy - v.y) * h) / v.h;
      return clamp({ x, y, w, h }, full);
    });

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const [px, py] = toViewBox(svg, e.clientX, e.clientY);
      zoomAt(e.deltaY < 0 ? 0.8 : 1.25, px, py);
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  });

  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    drag.current = { x: e.clientX, y: e.clientY, view, moved: false };
  };
  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    const d = drag.current;
    if (!d || !svgRef.current) return;
    const dx = e.clientX - d.x;
    const dy = e.clientY - d.y;
    if (!d.moved && Math.hypot(dx, dy) < 4) return;
    if (!d.moved) svgRef.current.setPointerCapture(e.pointerId);
    d.moved = true;
    const perPx = d.view.w / svgRef.current.getBoundingClientRect().width;
    setView(clamp({ ...d.view, x: d.view.x - dx * perPx, y: d.view.y - dy * perPx }, full));
  };
  const endDrag = () => {
    // El clic que cierra un arrastre no debe seleccionar un distrito.
    setTimeout(() => (drag.current = null));
  };
  const pick = (zone: string) => {
    if (drag.current?.moved) return;
    onSelect(zone);
  };

  const focus = hovered ?? selected;
  const focusZone = focus ? byZone.get(focus) : undefined;
  const center = (): [number, number] => [view.x + view.w / 2, view.y + view.h / 2];

  return (
    <div>
      <div className="relative overflow-hidden rounded-[24px] bg-sunken">
        <svg
          ref={svgRef}
          viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
          role="img"
          aria-label="Mapa de los distritos de La Libertad, de color según el riesgo; el punto marca la cartera expuesta"
          className={cx("block h-auto w-full touch-none select-none", zoom < 1 && "cursor-grab")}
          style={{ aspectRatio: `${W} / ${full.h}` }}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
          onPointerLeave={() => setHovered(null)}
        >
          {paths.map(({ zone, d }) => {
            const z = byZone.get(zone);
            const active = zone === selected;
            const hot = zone === hovered;
            return (
              <path
                key={zone}
                d={d}
                fill={z ? RISK_COLOR[z.properties.risk_level] : "var(--sep-strong)"}
                fillOpacity={active ? 0.55 : hot ? 0.42 : 0.24}
                stroke="#fff"
                strokeWidth={1}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
                className="cursor-pointer transition-[fill-opacity] duration-150"
                onPointerEnter={() => setHovered(zone)}
                onClick={() => z && pick(zone)}
              />
            );
          })}
          {/* Borde del distrito elegido, encima de sus vecinos */}
          {paths
            .filter((p) => p.zone === selected)
            .map(({ zone, d }) => (
              <path
                key={`${zone}-outline`}
                d={d}
                fill="none"
                stroke="var(--text)"
                strokeWidth={2}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
                pointerEvents="none"
              />
            ))}

          {dots.map(({ zone, x, y }) => {
            const p = zone.properties;
            const r = (2.5 + Math.sqrt(p.pct_portfolio_exposed / maxShare) * 4.5) * unit;
            const active = p.zone === selected;
            return (
              <circle
                key={p.zone}
                cx={x}
                cy={y}
                r={active ? r + 1.5 * unit : r}
                fill={RISK_COLOR[p.risk_level]}
                stroke="#fff"
                strokeWidth={1.25}
                vectorEffect="non-scaling-stroke"
                role="button"
                tabIndex={0}
                aria-label={`${p.name}: ${RISK_LABEL[p.risk_level].toLowerCase()}, exposición ${formatPercent(p.exposure)}`}
                className="cursor-pointer outline-none focus-visible:stroke-[var(--text)]"
                onPointerEnter={() => setHovered(p.zone)}
                onClick={() => pick(p.zone)}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect(p.zone)}
              />
            );
          })}
        </svg>

        {/* Distrito bajo el cursor o elegido */}
        {focusZone && (
          <div className="pointer-events-none absolute left-3 top-3 max-w-[calc(100%-96px)] rounded-[16px] bg-white/95 px-3.5 py-2.5 shadow-[0_6px_20px_-10px_rgba(60,20,10,0.35)]">
            <p className="truncate text-[13.5px] font-semibold">{focusZone.properties.name}</p>
            <p className="tnum text-[12px] text-muted">
              <span style={{ color: RISK_COLOR[focusZone.properties.risk_level] }}>●</span>{" "}
              {RISK_LABEL[focusZone.properties.risk_level]} · exposición{" "}
              {formatPercent(focusZone.properties.exposure)} ·{" "}
              {formatPercent(focusZone.properties.pct_portfolio_exposed, 1)} de la cartera
            </p>
          </div>
        )}

        <div className="absolute right-3 top-3 flex flex-col overflow-hidden rounded-[14px] bg-white/95 shadow-[0_6px_20px_-10px_rgba(60,20,10,0.35)]">
          <MapButton label="Acercar" onClick={() => zoomAt(0.6, ...center())}>
            <Plus size={16} />
          </MapButton>
          <MapButton label="Alejar" onClick={() => zoomAt(1 / 0.6, ...center())}>
            <Minus size={16} />
          </MapButton>
          <MapButton label="Ver toda la región" onClick={() => setView(full)} disabled={zoom >= 1}>
            <RotateCcw size={15} />
          </MapButton>
        </div>

        {shapesError && (
          <p className="absolute bottom-3 left-3 rounded-full bg-white/95 px-3 py-1 text-[12px] text-muted">
            No se pudieron cargar los límites; se muestran solo los puntos.
          </p>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted">
        {(["high", "medium", "low"] as const).map((level) => (
          <span key={level} className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLOR[level] }} />
            {RISK_LABEL[level].replace("Riesgo ", "").replace(/^./, (c) => c.toUpperCase())}
          </span>
        ))}
        <span>El punto crece con la cartera expuesta. Rueda o botones para acercar.</span>
      </div>
      <p className="mt-1 text-[11px] text-faint">Límites: IGN (HDX COD-AB) y OpenStreetMap.</p>
    </div>
  );
}

function MapButton({
  label,
  onClick,
  disabled,
  children,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className="grid h-9 w-9 place-items-center text-ink transition-colors hover:bg-sunken disabled:text-faint disabled:hover:bg-transparent"
    >
      {children}
    </button>
  );
}

function toViewBox(svg: SVGSVGElement, clientX: number, clientY: number): [number, number] {
  const ctm = svg.getScreenCTM();
  if (!ctm) return [0, 0];
  const p = new DOMPoint(clientX, clientY).matrixTransform(ctm.inverse());
  return [p.x, p.y];
}

/** Mantiene la vista dentro de la región. */
function clamp(v: View, full: View): View {
  return {
    ...v,
    x: Math.min(Math.max(v.x, full.x), full.x + full.w - v.w),
    y: Math.min(Math.max(v.y, full.y), full.y + full.h - v.h),
  };
}
