"""Copia a data/fallback/, en JSON, las tablas procesadas chicas que necesita el `DataContext`.

`data/processed/` no se versiona; `data/fallback/` sí, en JSON (los `.parquet` no se
versionan, y el JSON se puede revisar en los diffs). Con esta copia, la API arranca con
los datos reales en el VPS o en CI aunque no se hayan corrido los scripts de ETL (regla 9:
la demo no depende de internet). `app/datasets/context.py` lee primero `processed/` y,
si falta, `fallback/`.

Uso (desde backend/, después de correr los ETL):
    uv run python scripts/export_fallback.py
"""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger("export_fallback")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Las tablas que lee context.py. Las series largas y las geometrías no van al respaldo.
TABLES = (
    "business_types",
    "zones",
    "sector_seasonality",
    "sector_seasonality_bayes",  # scripts/bayes_seasonality.py
    "sector_income_volatility",  # scripts/bayes_seasonality.py
    "base_probabilities",
    "enfen_adjustment",
    "shock",
    "zone_exposure",
    "zone_monthly_risk",
    "zone_main_activity",  # app/datasets/zone_activity.py
    "zone_activity_seasonality",
    "zone_rainfall_current",  # app/datasets/zone_rainfall_current.py
)
MAX_BYTES = 1_000_000  # el respaldo se versiona: nada pesado


def export(data_dir: Path = DATA_DIR) -> list[str]:
    """Copia las tablas que existan y devuelve sus nombres."""
    processed, fallback = data_dir / "processed", data_dir / "fallback"
    fallback.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for name in TABLES:
        src = processed / f"{name}.parquet"
        if not src.is_file():
            logger.info("  - %s: no existe (falta correr su ETL)", name)
            continue
        text = (
            pd.read_parquet(src).to_json(
                orient="records",
                force_ascii=False,
                indent=1,
                date_format="iso",
                double_precision=15,
            )
            or "[]"
        )
        size = len(text.encode())
        if size > MAX_BYTES:
            raise SystemExit(f"{name} pesa {size} bytes en JSON: demasiado para el respaldo")
        (fallback / f"{name}.json").write_text(text + "\n", encoding="utf-8")
        copied.append(name)
        logger.info("  ✓ %s.json (%d KB)", name, max(1, size // 1024))
    return copied


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logger.info("Copiando tablas procesadas a %s", DATA_DIR / "fallback")
    copied = export()
    logger.info("%d de %d tablas copiadas", len(copied), len(TABLES))


if __name__ == "__main__":
    main()
