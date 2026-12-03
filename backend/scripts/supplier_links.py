"""Contagio por proveedores: giro → giro proveedor y la exposición de ese proveedor.

Propuesta, apartado 3: "Un zapatero de Alto Trujillo puede no inundarse, pero si el huaico
para a las curtiembres y proveedores de suelas de El Porvenir, su ingreso cae igual".

Entrada:
- data/fallback/supplier_business_types.json: tabla manual y versionada, giro → giro
  proveedor principal (`business_type`, `supplier_business_type`, `rationale`, `source`).
  Los giros sin proveedor claro son su propio proveedor. Si no hay fuente, `source` empieza
  con "supuesto".
- data/processed/business_types.parquet (o su copia en fallback/): el catálogo de giros.
- data/processed/sunat_companies.parquet: empresas activas por zona y giro (sunat_registry.py).
- data/processed/zone_exposure.parquet (o su copia en fallback/): exposición 0..1 por zona.

Cálculo:
- Exposición del proveedor = media de la exposición de las zonas donde están sus empresas,
  ponderada por empresas activas: Σ_z n_prov(z)·e(z) / Σ_z n_prov(z).
- Índice de co-ubicación (evidencia para la tabla): Σ_z p_giro(z)·LQ_prov(z), con p_giro(z)
  la parte de las empresas del giro que está en la zona z y LQ_prov(z) el cociente de
  localización del proveedor (su parte entre las empresas de z / su parte en la región).
  Mayor que 1: el giro está donde se concentran sus proveedores (cuero y calzado en El
  Porvenir). Solo se calcula si el proveedor es otro giro.

Límite: el padrón ubica a cada empresa por su domicilio fiscal, que en el agro suele estar
en Trujillo aunque los fundos estén en los valles.

Salida: data/processed/supplier_exposure.parquet (`business_type`,
`supplier_business_type`, `supplier_exposure`, `supplier_companies`, `colocation_index`,
`source`, `downloaded_on`).

Uso (desde backend/, después de sunat_registry.py y cenepred.py):
    uv run python scripts/supplier_links.py
"""

import json
import logging
import math
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger("supplier_links")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
LINKS_FILE = "supplier_business_types.json"
COLUMNS = ("business_type", "supplier_business_type", "rationale", "source")
ASSUMED = "supuesto"
SOURCE = (
    "tabla manual data/fallback/supplier_business_types.json; "
    "SUNAT, padrón reducido RUC; exposición: zone_exposure (CENEPRED)"
)


def load_links(path: Path) -> pd.DataFrame:
    """La tabla manual de proveedores, como texto."""
    return pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))


def _text(value: object) -> str:
    """Texto sin espacios a los lados; vacío si falta (None o NaN)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).strip()


def validate_links(links: pd.DataFrame, catalog: Iterable[str]) -> list[str]:
    """Problemas de la tabla frente al catálogo de giros; lista vacía si está bien."""
    missing = [c for c in COLUMNS if c not in links.columns]
    if missing:
        return [f"faltan columnas: {', '.join(missing)}"]
    ids = set(catalog)
    problems: list[str] = []
    for row in links.to_dict("records"):
        giro, supplier = str(row["business_type"]), str(row["supplier_business_type"])
        if giro not in ids:
            problems.append(f"giro fuera del catálogo: {giro!r}")
        if supplier not in ids:
            problems.append(f"proveedor fuera del catálogo: {supplier!r} (de {giro!r})")
        if not _text(row["rationale"]):
            problems.append(f"falta la justificación de {giro!r}")
        if not _text(row["source"]):
            problems.append(f"falta la fuente de {giro!r} (o la marca {ASSUMED!r})")
    duplicated = sorted(set(links.loc[links["business_type"].duplicated(), "business_type"]))
    problems.extend(f"giro repetido: {g!r}" for g in duplicated)
    return problems


def _companies_by_zone(companies: pd.DataFrame) -> pd.DataFrame:
    """Matriz zona × giro con las empresas activas (0 si no hay)."""
    return companies.pivot_table(
        index="zone",
        columns="business_type",
        values="active_companies",
        aggfunc="sum",
        fill_value=0,
    ).astype(float)


def colocation_index(by_zone: pd.DataFrame, business_type: str, supplier: str) -> float:
    """Σ_z p_giro(z)·LQ_prov(z): mayor que 1 si el giro está donde se concentra el proveedor."""
    columns = [str(c) for c in by_zone.columns]
    if business_type not in columns or supplier not in columns:
        return float("nan")
    matrix = by_zone.fillna(0.0).to_numpy(dtype=float)
    client = matrix[:, columns.index(business_type)]
    prov = matrix[:, columns.index(supplier)]
    zone_total = matrix.sum(axis=1)
    if client.sum() == 0 or prov.sum() == 0:
        return float("nan")
    share = np.divide(prov, zone_total, out=np.zeros_like(prov), where=zone_total > 0)
    lq = share / (prov.sum() / zone_total.sum())
    return float(np.sum(client / client.sum() * lq))


def supplier_exposure(
    links: pd.DataFrame, companies: pd.DataFrame, exposure: pd.DataFrame
) -> pd.DataFrame:
    """Exposición de cada proveedor, ponderada por sus empresas activas en cada zona."""
    by_zone = _companies_by_zone(companies)
    known = dict(zip(exposure["zone"].astype(str), exposure["exposure"].astype(float), strict=True))
    without = sorted(set(by_zone.index) - set(known))
    if without:
        logger.warning("  ! %d zonas con empresas y sin exposición: no cuentan", len(without))
    by_zone = by_zone.loc[[z for z in by_zone.index if z in known]]
    weights = np.clip(np.array([known[z] for z in by_zone.index]), 0.0, 1.0)

    rows: list[dict[str, object]] = []
    for row in links.to_dict("records"):
        giro, supplier = str(row["business_type"]), str(row["supplier_business_type"])
        counts = (
            by_zone[supplier].to_numpy(dtype=float)
            if supplier in by_zone
            else np.zeros(len(by_zone))
        )
        n = float(counts.sum())
        rows.append(
            {
                "business_type": giro,
                "supplier_business_type": supplier,
                "supplier_exposure": float(np.dot(counts, weights) / n) if n > 0 else float("nan"),
                "supplier_companies": int(n),
                "colocation_index": (
                    colocation_index(by_zone, giro, supplier) if giro != supplier else float("nan")
                ),
            }
        )
    return pd.DataFrame(rows)


def _read(data_dir: Path, name: str, *, fallback: bool = True) -> pd.DataFrame:
    """La tabla procesada o, si se permite, su copia de data/fallback/."""
    processed = data_dir / "processed" / f"{name}.parquet"
    if processed.is_file():
        return pd.read_parquet(processed)
    backup = data_dir / "fallback" / f"{name}.json"
    if fallback and backup.is_file():
        return pd.read_json(backup)
    raise SystemExit(f"Falta {processed}: corre antes su script de ETL")


def build(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Valida la tabla manual y calcula la exposición de cada proveedor."""
    links = load_links(data_dir / "fallback" / LINKS_FILE)
    catalog = _read(data_dir, "business_types")["id"].astype(str)
    problems = validate_links(links, catalog)
    if problems:
        raise SystemExit("Tabla de proveedores inválida:\n  - " + "\n  - ".join(problems))
    companies = _read(data_dir, "sunat_companies", fallback=False)
    out = supplier_exposure(links, companies, _read(data_dir, "zone_exposure"))
    out["source"] = SOURCE
    downloaded = companies["downloaded_on"].max() if "downloaded_on" in companies else None
    out["downloaded_on"] = downloaded
    return out


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    out = build()
    path = DATA_DIR / "processed" / "supplier_exposure.parquet"
    out.to_parquet(path, index=False)
    linked = [
        r for r in out.to_dict("records") if r["business_type"] != r["supplier_business_type"]
    ]
    logger.info("Giro ← proveedor: exposición del proveedor (empresas) · co-ubicación")
    for r in linked:
        logger.info(
            "  %-16s ← %-16s %.3f (%5d) · %.2f",
            r["business_type"],
            r["supplier_business_type"],
            r["supplier_exposure"],
            r["supplier_companies"],
            r["colocation_index"],
        )
    logger.info(
        "✓ %s: %d giros, %d con proveedor propio", path.name, len(out), len(out) - len(linked)
    )


if __name__ == "__main__":
    main()
