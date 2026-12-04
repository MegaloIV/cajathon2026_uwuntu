import type { ZoneExposure } from "@/api/types";
import { cx } from "@/lib/cx";
import { formatPercent } from "@/lib/format";
import { RISK_COLOR } from "./labels";

const WIDTH = 420;
const PAD = 26;

type ExposureMapProps = {
  zones: ZoneExposure[];
  selected: string | null;
  onSelect: (zone: string) => void;
};

export function ExposureMap({ zones, selected, onSelect }: ExposureMapProps) {
  if (zones.length === 0) return null;
  const lons = zones.map((z) => z.geometry.coordinates[0]);
  const lats = zones.map((z) => z.geometry.coordinates[1]);
  const [minLon, maxLon] = [Math.min(...lons), Math.max(...lons)];
  const [minLat, maxLat] = [Math.min(...lats), Math.max(...lats)];
  // Un grado de longitud mide menos que uno de latitud: se corrige con el coseno.
  const lonScale = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180);
  const spanX = Math.max((maxLon - minLon) * lonScale, 1e-6);
  const spanY = Math.max(maxLat - minLat, 1e-6);
  const scale = (WIDTH - PAD * 2) / Math.max(spanX, spanY);
  const width = spanX * scale + PAD * 2;
  const height = spanY * scale + PAD * 2;
  const maxShare = Math.max(...zones.map((z) => z.properties.pct_portfolio_exposed), 0.01);
  const ordered = [...zones].sort(
    (a, b) => b.properties.pct_portfolio_exposed - a.properties.pct_portfolio_exposed,
  );

  return (
    <div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Mapa de puntos: un punto por distrito, de color según el riesgo y de tamaño según la cartera expuesta"
        className="h-auto w-full rounded-[24px] bg-sunken"
      >
        {ordered.map((zone) => {
          const [lon, lat] = zone.geometry.coordinates;
          const x = PAD + (lon - minLon) * lonScale * scale;
          const y = PAD + (maxLat - lat) * scale;
          const p = zone.properties;
          const radius = 5 + Math.sqrt(p.pct_portfolio_exposed / maxShare) * 11;
          const active = selected === p.zone;
          return (
            <g
              key={p.zone}
              role="button"
              tabIndex={0}
              aria-label={`${p.name}: exposición ${formatPercent(p.exposure)}`}
              onClick={() => onSelect(p.zone)}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect(p.zone)}
              className="cursor-pointer outline-none [&:focus-visible>circle:last-of-type]:stroke-ink"
            >
              <title>{`${p.name} · exposición ${formatPercent(p.exposure)} · ${formatPercent(p.pct_portfolio_exposed, 1)} de la cartera`}</title>
              {active && (
                <circle
                  cx={x}
                  cy={y}
                  r={radius + 5}
                  fill="none"
                  stroke="var(--text)"
                  strokeWidth={2}
                />
              )}
              <circle
                cx={x}
                cy={y}
                r={radius}
                fill={RISK_COLOR[p.risk_level]}
                fillOpacity={active ? 0.95 : 0.7}
                stroke="#fff"
                strokeWidth={1.5}
              />
              {active && (
                <text
                  x={x}
                  y={y - radius - 9}
                  textAnchor="middle"
                  className="fill-ink text-[11px] font-semibold"
                  paintOrder="stroke"
                  stroke="#fff"
                  strokeWidth={3}
                >
                  {p.name}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <div className={cx("mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted")}>
        {(
          [
            ["high", "Alto"],
            ["medium", "Medio"],
            ["low", "Bajo"],
          ] as const
        ).map(([level, label]) => (
          <span key={level} className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLOR[level] }} />
            {label}
          </span>
        ))}
        <span>El tamaño es la parte de la cartera expuesta.</span>
      </div>
    </div>
  );
}
