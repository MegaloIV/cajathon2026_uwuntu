"""ETL de `shock`: cuánto cae el ingreso de cada sector en cada escenario climático.

Método de docs/backend/fuentes-datos-etl.md §2.6, con las series del BCRP de los 15
sectores de scripts/bcrp_sectors.py:

1. Años análogos: los Niños de 1998, 2017 y 2023, clasificados con el ICEN
   (data/processed/icen_summers.parquet), no por su fama: 2017 es `heavy_rains` porque
   el ENFEN lo da como Niño costero moderado.
2. Para cada sector y año análogo:
   `caída = 1 − (enero a abril del año análogo) / (enero a abril esperado)`, con el
   esperado = enero a abril del año anterior × el crecimiento anual de la tendencia
   (promedio geométrico de los TREND_YEARS años previos al año anterior).
3. Se promedian los análogos de cada escenario. Una caída negativa (el sector creció más
   que su tendencia) se deja en 0: el escenario mide el golpe, y un Niño no se usa para
   proyectar más ingresos. La columna `raw_drop` guarda el valor sin recortar.
4. `normal` = 0 por definición.
5. Orden monótono (máximo acumulado): las series nacionales mezclan el Niño con otras
   crisis (la recesión y las protestas de 2023, la crisis asiática de 1998), y en 9 de
   15 sectores la caída no crece de un escenario al siguiente. Por sector, cada escenario
   toma el máximo entre su caída y la de los escenarios más suaves:
   `normal ≤ heavy_rains ≤ strong_nino ≤ extreme_nino`. `raw_drop` conserva el promedio
   de los análogos tal como salió, sin recortar ni subir; `drop` es el valor final.
6. Si a un sector le falta un escenario (las series de La Libertad empiezan en 2005 y la
   de turismo termina en 2019): entre dos vecinos, su promedio (`normal` = 0 cuenta como
   vecino); si es el escenario más alto, el vecino de abajo × la razón entre los dos
   escenarios en los sectores que tienen ambos (nunca menor que 1). Se marca `supuesto`.

Las series nacionales se piden desde HISTORY_START para cubrir 1998; la copia cruda queda
en data/raw/bcrp_history_<fecha>.json.

Si hay que corregir una tabla que ya existe sin volver a descargar (por ejemplo, la copia de
data/fallback/shock.json), `--fix-fallback` le aplica solo el paso 5.

Salida: data/processed/shock.parquet (`scenario`, `sector`, `drop`, `raw_drop`,
`analog_years`, `n_analogs`, `series_id`, `geography`, `source`, `downloaded_on`).

Uso (desde backend/):
    uv run python -m scripts.shock_analogs            # descarga y guarda copia en data/raw/
    uv run python -m scripts.shock_analogs --offline  # usa la última copia de data/raw/
    uv run python -m scripts.shock_analogs --fix-fallback  # corrige data/fallback/shock.json
"""

import argparse
import itertools
import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from scripts.bcrp_sectors import SECTORS, SOURCE as BCRP_SOURCE, SectorSeries, fetch, parse_response

logger = logging.getLogger("shock_analogs")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HISTORY_START = 1994  # año inicial de las series nacionales en BCRPData
ANALOG_YEARS = (1998, 2017, 2023)
TREND_YEARS = 3
SHOCK_MONTHS = (1, 2, 3, 4)  # enero a abril: el verano de lluvias en la costa norte

Scenario = Literal["normal", "heavy_rains", "strong_nino", "extreme_nino"]
SCENARIOS: tuple[Scenario, ...] = ("normal", "heavy_rains", "strong_nino", "extreme_nino")
NINO_SCENARIOS: tuple[Scenario, ...] = ("heavy_rains", "strong_nino", "extreme_nino")


def window_total(
    series: pd.Series, year: int, months: Sequence[int] = SHOCK_MONTHS
) -> float | None:
    """Suma de los meses indicados de un año; None si falta alguno."""
    idx = pd.DatetimeIndex(pd.to_datetime(series.index))
    wanted = [pd.Timestamp(year, m, 1) for m in months]
    values = pd.Series(series.to_numpy(dtype=float), index=idx).reindex(wanted).to_numpy()
    if not np.isfinite(values).all():
        return None
    return float(values.sum())


def expected_total(series: pd.Series, year: int, trend_years: int = TREND_YEARS) -> float | None:
    """Enero a abril esperado sin Niño: el del año anterior × el crecimiento de la tendencia."""
    previous = window_total(series, year - 1)
    reference = window_total(series, year - 1 - trend_years)
    if previous is None or reference is None or previous <= 0 or reference <= 0:
        return None
    growth = (previous / reference) ** (1 / trend_years)
    return previous * growth


def analog_drop(series: pd.Series, year: int, trend_years: int = TREND_YEARS) -> float | None:
    """1 − real / esperado en enero a abril del año análogo; None si la serie no lo cubre."""
    actual = window_total(series, year)
    expected = expected_total(series, year, trend_years)
    if actual is None or expected is None:
        return None
    return 1 - actual / expected


@dataclass(frozen=True)
class ShockCell:
    """Caída de un sector en un escenario."""

    drop: float
    raw_drop: float | None  # promedio sin recortar; None si se interpoló
    analog_years: tuple[int, ...]
    assumed: str | None = None  # motivo del supuesto, si no sale de un análogo


def observed_drops(series: pd.Series, analogs: Mapping[int, Scenario]) -> dict[Scenario, ShockCell]:
    """Promedio de las caídas de los análogos de cada escenario que la serie cubre."""
    by_scenario: dict[Scenario, list[tuple[int, float]]] = {}
    for year, scenario in sorted(analogs.items()):
        drop = analog_drop(series, year)
        if drop is not None and scenario != "normal":
            by_scenario.setdefault(scenario, []).append((year, drop))
    cells: dict[Scenario, ShockCell] = {}
    for scenario, pairs in by_scenario.items():
        raw = float(np.mean([d for _, d in pairs]))
        cells[scenario] = ShockCell(
            drop=max(raw, 0.0), raw_drop=raw, analog_years=tuple(y for y, _ in pairs)
        )
    return cells


def scenario_ratio(
    observed: Mapping[str, Mapping[Scenario, ShockCell]], upper: Scenario, lower: Scenario
) -> float:
    """Media de `upper` / media de `lower` en los sectores que tienen ambos (mínimo 1)."""
    pairs = [
        (cells[upper].drop, cells[lower].drop)
        for cells in observed.values()
        if upper in cells and lower in cells
    ]
    if not pairs:
        return 1.0
    up, low = (float(np.mean(x)) for x in zip(*pairs, strict=True))
    return max(up / low, 1.0) if low > 0 else 1.0


def fill_missing(
    observed: Mapping[str, Mapping[Scenario, ShockCell]],
) -> dict[str, dict[Scenario, ShockCell]]:
    """Completa los escenarios sin análogo de cada sector (supuesto) y agrega `normal` = 0."""
    filled: dict[str, dict[Scenario, ShockCell]] = {}
    for sector, cells in observed.items():
        out: dict[Scenario, ShockCell] = {"normal": ShockCell(0.0, None, ())}
        out.update(cells)
        for i, scenario in enumerate(NINO_SCENARIOS):
            if scenario in out:
                continue
            lower = SCENARIOS[i]  # el de abajo ya está (normal o completado antes)
            upper: Scenario | None = next((s for s in NINO_SCENARIOS[i + 1 :] if s in cells), None)
            if upper is not None:
                value = (out[lower].drop + cells[upper].drop) / 2
                why = f"supuesto: sin año análogo en la serie; promedio de {lower} y {upper}"
            else:
                ratio = scenario_ratio(observed, scenario, lower)
                value = out[lower].drop * ratio
                why = (
                    f"supuesto: sin año análogo en la serie; {lower} × {ratio:.2f}"
                    f" (razón {scenario}/{lower} en los sectores que tienen ambos)"
                )
            out[scenario] = ShockCell(value, None, (), assumed=why)
        filled[sector] = out
    return filled


def ordering_problems(table: pd.DataFrame) -> list[str]:
    """Avisos si el promedio entre sectores no cumple extreme ≥ strong ≥ heavy."""
    by_sector: dict[str, dict[str, float]] = {}
    for sector, scenario, drop in zip(
        table["sector"], table["scenario"], table["drop"], strict=True
    ):
        by_sector.setdefault(str(sector), {})[str(scenario)] = float(drop)
    means = {
        sc: float(np.mean([d[sc] for d in by_sector.values() if sc in d])) for sc in NINO_SCENARIOS
    }
    problems = [
        f"Promedio de {upper} ({means[upper]:.3f}) menor que el de {lower} ({means[lower]:.3f})"
        for lower, upper in itertools.pairwise(NINO_SCENARIOS)
        if means[upper] < means[lower]
    ]
    for sector, drops in by_sector.items():
        values = [drops[sc] for sc in NINO_SCENARIOS]
        if any(b < a for a, b in itertools.pairwise(values)):
            problems.append(f"Sector {sector}: el orden por escenario no es creciente")
    return problems


def enforce_monotone(table: pd.DataFrame) -> pd.DataFrame:
    """Copia de la tabla con `drop` en máximo acumulado según `SCENARIOS` en cada sector.

    Garantiza `normal ≤ heavy_rains ≤ strong_nino ≤ extreme_nino`. Es idempotente y no toca
    `raw_drop`. En las filas que sube, `source` agrega el motivo.
    """
    out = table.copy()
    out["drop"] = out["drop"].astype(float)
    rank = {sc: i for i, sc in enumerate(SCENARIOS)}
    for sector in out["sector"].unique():
        rows = out.loc[out["sector"] == sector]
        order = sorted(rows.index, key=lambda i: rank[str(out.at[i, "scenario"])])
        top = 0.0
        for i in order:
            value = float(out.at[i, "drop"])
            if value < top:
                before = f"{value:.4f}"
                out.at[i, "drop"] = top
                out.at[i, "source"] = (
                    f"{out.at[i, 'source']}; subido de {before} a {top:.4f} por el orden"
                    " monótono (máximo acumulado)"
                )
            else:
                top = value
    return out


def _source(sector: SectorSeries, cell: ShockCell, scenario: Scenario) -> str:
    if scenario == "normal":
        return "definición (§2.6): sin Niño no hay caída"
    if cell.assumed:
        return cell.assumed
    clipped = "; creció más que su tendencia → 0" if (cell.raw_drop or 0) < 0 else ""
    return (
        f"{BCRP_SOURCE}, serie {sector.series_id}: enero-abril del año análogo vs. el año"
        f" anterior × tendencia de {TREND_YEARS} años; análogos clasificados con el ICEN"
        f" (IGP){clipped}"
    )


def build_shock(
    series: pd.DataFrame, analogs: Mapping[int, Scenario], downloaded_on: date
) -> pd.DataFrame:
    """Tabla shock: una fila por escenario y sector."""
    observed: dict[str, dict[Scenario, ShockCell]] = {}
    for sec in SECTORS:
        sub = series.loc[series["series_id"] == sec.series_id]
        values = pd.Series(
            np.asarray(sub["value"], dtype=float), index=pd.DatetimeIndex(sub["period"])
        )
        observed[sec.sector] = observed_drops(values, analogs)
    filled = fill_missing(observed)
    rows: list[dict[str, Any]] = [
        {
            "scenario": scenario,
            "sector": sec.sector,
            "drop": round(cell.drop, 4),
            "raw_drop": None if cell.raw_drop is None else round(cell.raw_drop, 4),
            "analog_years": ", ".join(map(str, cell.analog_years)),
            "n_analogs": len(cell.analog_years),
            "series_id": sec.series_id,
            "geography": sec.geography,
            "source": _source(sec, cell, scenario),
            "downloaded_on": downloaded_on,
        }
        for sec in SECTORS
        for scenario in SCENARIOS
        for cell in (filled[sec.sector][scenario],)
    ]
    return enforce_monotone(pd.DataFrame(rows))


def analog_scenarios(
    summers: pd.DataFrame, years: Sequence[int] = ANALOG_YEARS
) -> dict[int, Scenario]:
    """Escenario de cada año análogo según la clasificación del ICEN."""
    by_name: dict[str, Scenario] = {sc: sc for sc in SCENARIOS}
    by_year: dict[int, Scenario] = {
        int(y): by_name[str(sc)]
        for y, sc in zip(summers["summer"], summers["scenario"], strict=True)
    }
    missing = [y for y in years if y not in by_year]
    if missing:
        raise ValueError(f"Años análogos sin clasificar en icen_summers: {missing}")
    return {y: by_year[y] for y in years}


def fix_fallback(path: Path) -> int:
    """Aplica `enforce_monotone` a una copia de respaldo en JSON; devuelve las filas subidas."""
    table = pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))
    fixed = enforce_monotone(table)
    changed = sum(f != t for f, t in zip(fixed["drop"], table["drop"], strict=True))
    if changed:
        text = fixed.to_json(
            orient="records", force_ascii=False, indent=1, date_format="iso", double_precision=15
        )
        path.write_text((text or "[]") + chr(10), encoding="utf-8")
    logger.info("%s: %d filas subidas por el orden monótono", path.name, changed)
    return changed


def _latest_raw() -> Path:
    files = sorted((DATA_DIR / "raw").glob("bcrp_history_*.json"))
    if not files:
        raise SystemExit("No hay copia en data/raw/: corre el script sin --offline")
    return files[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL de shock: caída por sector y escenario")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    parser.add_argument(
        "--fix-fallback",
        action="store_true",
        help="solo aplicar el orden monótono a data/fallback/shock.json, sin descargar",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.fix_fallback:
        fix_fallback(DATA_DIR / "fallback" / "shock.json")
        return

    if args.offline:
        raw_path = _latest_raw()
        payloads: dict[str, Any] = json.loads(raw_path.read_text())
        downloaded_on = date.fromisoformat(raw_path.stem.removeprefix("bcrp_history_"))
    else:
        downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
        payloads = {}
        for sec in SECTORS:
            logger.info("Descargando %s (%s) desde %d", sec.series_id, sec.sector, HISTORY_START)
            payloads[sec.series_id] = fetch(sec.series_id, downloaded_on.year, HISTORY_START)
        raw_path = DATA_DIR / "raw" / f"bcrp_history_{downloaded_on.isoformat()}.json"
        raw_path.write_text(json.dumps(payloads, ensure_ascii=False))

    series = pd.concat(
        [parse_response(payloads[sec.series_id], sec.series_id) for sec in SECTORS],
        ignore_index=True,
    )
    summers = pd.read_parquet(DATA_DIR / "processed" / "icen_summers.parquet")
    analogs = analog_scenarios(summers)
    shock = build_shock(series, analogs, downloaded_on)
    shock.to_parquet(DATA_DIR / "processed" / "shock.parquet", index=False)

    logger.info("Años análogos: %s", ", ".join(f"{y} → {s}" for y, s in analogs.items()))
    pivot = shock.pivot(index="sector", columns="scenario", values="drop")[list(SCENARIOS)]
    logger.info("Caída por sector (enero-abril):\n%s", pivot.round(3).to_string())
    logger.info("Promedio:\n%s", pivot.mean().round(3).to_string())
    for problem in ordering_problems(shock):
        logger.warning(problem)


if __name__ == "__main__":
    main()
