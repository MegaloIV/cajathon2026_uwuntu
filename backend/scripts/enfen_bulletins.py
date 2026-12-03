"""ETL de los comunicados oficiales del ENFEN: estado vigente y `enfen_adjustment`.

Fuente: colección "Comunicados ENFEN" en gob.pe (SENAMHI), con el PDF de cada comunicado
desde 2020. Método de docs/backend/fuentes-datos-etl.md §2.3:

1. De cada comunicado se leen el número, la fecha, el estado del sistema de alerta y la
   magnitud esperada de El Niño costero. Desde 2022 muchos traen además la **tabla de
   probabilidades de la magnitud** del evento en la región Niño 1+2 para el verano que
   viene (diciembre a marzo).
2. Estado ENFEN → contrato: "No activo" → `inactive`, "Vigilancia de El Niño costero" →
   `watch`, "Alerta de El Niño costero" → `alert`. Una vigilancia o alerta de **La Niña**
   costera cuenta como `inactive`: para el Niño no hay aviso (y La Niña no trae las lluvias
   del norte que mide el motor).
3. Magnitud → escenario, como en scripts/icen.py: La Niña o neutro → `normal`, débil o
   moderado → `heavy_rains`, fuerte → `strong_nino`, extraordinario → `extreme_nino`.
4. `enfen_adjustment[status][scenario] = prob_enfen / prob_base`. `prob_enfen` es el
   promedio de las tablas de los comunicados de ese estado: primero se promedian los
   comunicados de un mismo verano y después los veranos, para que un evento con muchos
   comunicados no pese más que otro. Las tablas vienen redondeadas a enteros (0 % no es
   imposible): el multiplicador nunca baja de MIN_MULTIPLIER, para no anular un escenario
   y para que los escenarios que la tabla da en 0 % conserven el orden de su probabilidad
   base. Ningún comunicado de vigilancia trae tabla: para `watch` se usa el promedio de
   las probabilidades de `inactive` y `alert`, marcado como supuesto.

`domain/scenarios.py` multiplica la probabilidad base por el ajuste y normaliza; por eso
solo importan las proporciones entre los multiplicadores de un mismo estado.

Salidas:
- data/processed/enfen_bulletins.parquet: cada comunicado leído.
- data/processed/enfen_adjustment.parquet: multiplicador por estado y escenario.
- data/fallback/enfen_status.json: estado vigente (forma de `app.db.enfen.CurrentEnfenStatus`).

Uso (desde backend/; necesita el grupo etl por pdfplumber):
    uv run --group etl python scripts/enfen_bulletins.py            # descarga a data/raw/
    uv run --group etl python scripts/enfen_bulletins.py --offline  # usa la última copia
"""

import argparse
import importlib
import json
import logging
import re
import time
import unicodedata
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import pandas as pd

logger = logging.getLogger("enfen_bulletins")

GOB_PE = "https://www.gob.pe"
COLLECTION_URL = f"{GOB_PE}/institucion/senamhi/colecciones/1308-comunicados-enfen"
SOURCE = "Comunicados oficiales ENFEN (gob.pe, colección 1308)"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_ALLOWED_PREFIXES = (f"{GOB_PE}/", "https://cdn.www.gob.pe/")

Status = Literal["inactive", "watch", "alert"]
Magnitude = Literal["weak", "moderate", "strong", "extraordinary"]
Scenario = Literal["normal", "heavy_rains", "strong_nino", "extreme_nino"]
Event = Literal["el_nino", "la_nina"]

STATUSES: tuple[Status, ...] = ("inactive", "watch", "alert")
SCENARIOS: tuple[Scenario, ...] = ("normal", "heavy_rains", "strong_nino", "extreme_nino")
# Categorías de la tabla de probabilidades de El Niño costero (región Niño 1+2).
CATEGORIES = ("la_nina", "neutral", "weak", "moderate", "strong", "extraordinary")
SCENARIO_BY_CATEGORY: dict[str, Scenario] = {
    "la_nina": "normal",
    "neutral": "normal",
    "weak": "heavy_rains",
    "moderate": "heavy_rains",
    "strong": "strong_nino",
    "extraordinary": "extreme_nino",
}
# Las tablas vienen en enteros: un escenario en 0 % conserva un décimo de su probabilidad base.
MIN_MULTIPLIER = 0.1

_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "setiembre": 9,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
_MAGNITUDE_WORDS: dict[str, Magnitude] = {
    "debil": "weak",
    "moderada": "moderate",
    "moderado": "moderate",
    "fuerte": "strong",
    "extraordinaria": "extraordinary",
    "extraordinario": "extraordinary",
}

_ITEM_LINK = re.compile(
    r'href="(/institucion/senamhi/informes-publicaciones/\d+-([^"?#]*enfen[^"?#]*))"'
)
_PDF_LINK = re.compile(
    r'https://cdn\.www\.gob\.pe/uploads/document/file/\d+/(?!preview_)[^"\s]+\.pdf(?:\?v=\d+)?'
)
_HEADER = re.compile(
    r"COMUNICADO\s+(OFICIAL|EXTRAORDINARIO)\s+(?:DEL?\s+)?ENFEN\s+N\s*[°ºo.]*\s*(\d{1,2})\s*-\s*(\d{4})",
    re.IGNORECASE,
)
_SLUG = re.compile(r"(extraordinario)?.*?n-?(\d{1,2})-(\d{4})$")
_DATE_PATTERN = r"(\d{1,2})\s+(?:de\s+)?(" + "|".join(_MONTHS) + r")\s+(?:de\s+|del\s+)?(\d{4})"
_DATE = re.compile(_DATE_PATTERN, re.IGNORECASE)
_SIGNED_DATE = re.compile(r"(?:Callao|Lima),\s+" + _DATE_PATTERN, re.IGNORECASE)
_STATUS = re.compile(
    r"\b(no\s+activo|(vigilancia|alerta)\s+de\s+(el\s+niño|la\s+niña)\s+coster[oa])",
    re.IGNORECASE,
)
_MAGNITUDE = re.compile(
    r"(?:magnitud(?:es)?\b[^.]{0,120}?|cálid[ao]s?\s+)(?<!muy )\b"
    r"(débil|moderad[ao]|fuerte|extraordinari[ao])",
    re.IGNORECASE,
)
_CENTRAL_PACIFIC = re.compile(r"3\.4|pacífico\s+(?:ecuatorial\s+)?central", re.IGNORECASE)
_SUMMER = re.compile(r"diciembre\s+(\d{4})\s*-\s*marzo\s+(\d{4})", re.IGNORECASE)


@dataclass(frozen=True)
class Bulletin:
    """Lo que se lee de un comunicado."""

    number: int
    year: int
    kind: Literal["official", "extraordinary"]
    issued_on: date
    status_text: str
    event: Event | None  # evento del sistema de alerta (None si no activo)
    status: Status
    expected_magnitude: Magnitude | None
    probabilities: dict[str, float] | None  # categoría → probabilidad (suma 1)
    target_summer: int | None  # año en que termina el verano de la tabla

    @property
    def label(self) -> str:
        kind = "Oficial" if self.kind == "official" else "Extraordinario"
        return f"Comunicado {kind} ENFEN N.° {self.number:02d}-{self.year}"


# --- lectura del texto ---------------------------------------------------------------


def _fold(text: str) -> str:
    """Minúsculas y sin tildes, para comparar etiquetas."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def parse_header(
    text: str, slug: str = ""
) -> tuple[int, int, Literal["official", "extraordinary"]]:
    """Número, año y tipo del comunicado; si el PDF no lo trae, se lee del nombre en gob.pe."""
    m = _HEADER.search(text)
    if m:
        kind = "extraordinary" if m.group(1).lower() == "extraordinario" else "official"
        return int(m.group(2)), int(m.group(3)), kind
    s = _SLUG.search(slug)
    if not s:
        raise ValueError(f"Comunicado sin número reconocible: {slug!r}")
    return int(s.group(2)), int(s.group(3)), "extraordinary" if s.group(1) else "official"


def parse_issued_on(text: str, year: int) -> date:
    """Primera fecha del comunicado ('30 noviembre 2026', '13 de abril de 2023').

    Algunos de 2020 no la traen arriba: entonces se usa la de la firma ("Callao, 09 de
    noviembre de 2020").

    Si el año no coincide con el del número (el N.° 17-2026 dice "28 septiembre 2027"),
    manda el del número: los comunicados se numeran por año de emisión.
    """
    m = _DATE.search(text[:1500]) or _SIGNED_DATE.search(text)
    if not m:
        raise ValueError("Comunicado sin fecha reconocible")
    day, month, found_year = int(m.group(1)), _MONTHS[m.group(2).lower()], int(m.group(3))
    if found_year != year:
        logger.warning("Fecha con año %d en el comunicado %d: se usa %d", found_year, year, year)
    return date(year, month, day)


def parse_status(text: str) -> tuple[str, Event | None, Status]:
    """Estado del sistema de alerta → (texto, evento, estado del contrato).

    Una vigilancia o alerta de La Niña costera es `inactive` para el Niño.
    """
    start = _HEADER.search(text)
    m = _STATUS.search(text, start.end() if start else 0)
    if not m:
        raise ValueError("Comunicado sin estado del sistema de alerta")
    status_text = re.sub(r"\s+", " ", m.group(1)).strip()
    if m.group(2) is None:
        return status_text, None, "inactive"
    event: Event = "la_nina" if "nina" in _fold(m.group(3)) else "el_nino"
    if event == "la_nina":
        return status_text, event, "inactive"
    return status_text, event, "alert" if m.group(2).lower() == "alerta" else "watch"


def magnitude_from_text(text: str) -> Magnitude | None:
    """Primera magnitud de El Niño costero en el resumen, sin las frases del Pacífico central.

    Vale "magnitud extraordinaria" y también "condiciones cálidas débiles" (magnitud de
    las condiciones del ICEN), lo que aparezca primero.
    """
    start = _HEADER.search(text)
    summary = text[start.end() if start else 0 :][:3000]
    for sentence in re.split(r"\.\s", summary):
        if _CENTRAL_PACIFIC.search(sentence):
            continue
        m = _MAGNITUDE.search(sentence)
        if m:
            return _MAGNITUDE_WORDS[_fold(m.group(1))]
    return None


def _category(label: str) -> str | None:
    """Etiqueta de una fila de la tabla → categoría (None si no es una fila de datos)."""
    folded = _fold(label)
    if "nina" in folded:
        return "la_nina"
    if "neutr" in folded:
        return "neutral"
    if "muy fuerte" in folded:
        return "very_strong"  # solo existe en la tabla del Pacífico central
    for word, magnitude in _MAGNITUDE_WORDS.items():
        if word in folded:
            return magnitude
    return None


def _row_value(row: Sequence[str | None]) -> tuple[str, int] | None:
    cells = [c.strip() for c in row if c and c.strip()]
    if len(cells) < 2 or not re.fullmatch(r"\d{1,3}", cells[-1]):
        return None
    return " ".join(cells[:-1]), int(cells[-1])


def parse_probability_table(
    tables: Sequence[Sequence[Sequence[str | None]]],
) -> tuple[dict[str, float], int | None] | None:
    """Tabla de magnitudes de El Niño costero → (categoría → probabilidad, verano).

    La de la región Niño 1+2 se reconoce porque su máxima categoría es "Extraordinario";
    la del Pacífico central usa "Muy fuerte". Las probabilidades se normalizan a 1.
    """
    for table in tables:
        probs = dict.fromkeys(CATEGORIES, 0.0)
        found: set[str] = set()
        for row in table:
            parsed = _row_value(row)
            category = _category(parsed[0]) if parsed else None
            if parsed and category in probs:
                probs[category] += parsed[1]
                found.add(category)
        total = sum(probs.values())
        if "extraordinary" not in found or total <= 0:
            continue
        header = " ".join(c for c in table[0] if c) if table else ""
        summer = _SUMMER.search(header)
        return {k: v / total for k, v in probs.items()}, int(summer.group(2)) if summer else None
    return None


def expected_magnitude(
    status: Status, text: str, probabilities: dict[str, float] | None
) -> Magnitude | None:
    """Magnitud esperada del Niño costero: la más probable de la tabla o la que dice el texto."""
    if status == "inactive":
        return None
    if probabilities:
        nino = {k: probabilities[k] for k in ("weak", "moderate", "strong", "extraordinary")}
        best = max(nino, key=lambda k: nino[k])
        if nino[best] > 0:
            return best  # type: ignore[return-value]  # las claves son Magnitude
    return magnitude_from_text(text)


def parse_bulletin(
    text: str, tables: Sequence[Sequence[Sequence[str | None]]], slug: str = ""
) -> Bulletin:
    """Texto y tablas de un comunicado → Bulletin."""
    number, year, kind = parse_header(text, slug)
    status_text, event, status = parse_status(text)
    table = parse_probability_table(tables)
    probabilities, summer = table if table else (None, None)
    return Bulletin(
        number=number,
        year=year,
        kind=kind,
        issued_on=parse_issued_on(text, year),
        status_text=status_text,
        event=event,
        status=status,
        expected_magnitude=expected_magnitude(status, text, probabilities),
        probabilities=probabilities,
        target_summer=summer,
    )


# --- multiplicadores -----------------------------------------------------------------


def scenario_probabilities(categories: dict[str, float]) -> dict[Scenario, float]:
    """Probabilidades por categoría de la tabla → por escenario del contrato."""
    out = dict.fromkeys(SCENARIOS, 0.0)
    for category, p in categories.items():
        out[SCENARIO_BY_CATEGORY[category]] += p
    return out


def average_by_summer(bulletins: Sequence[Bulletin]) -> tuple[dict[Scenario, float], list[int]]:
    """Promedio de las tablas: primero dentro de cada verano y después entre veranos."""
    by_summer: dict[int, list[dict[Scenario, float]]] = {}
    for b in bulletins:
        if b.probabilities:
            summer = b.target_summer or b.year + 1
            by_summer.setdefault(summer, []).append(scenario_probabilities(b.probabilities))
    if not by_summer:
        raise ValueError("No hay comunicados con tabla de probabilidades")
    summer_means: list[dict[Scenario, float]] = [
        {sc: sum(t[sc] for t in tables) / len(tables) for sc in SCENARIOS}
        for tables in by_summer.values()
    ]
    mean: dict[Scenario, float] = {
        sc: sum(m[sc] for m in summer_means) / len(summer_means) for sc in SCENARIOS
    }
    return mean, sorted(by_summer)


def multipliers(
    enfen: dict[Scenario, float], base: dict[str, float], minimum: float = MIN_MULTIPLIER
) -> dict[Scenario, float]:
    """prob_enfen / prob_base, nunca menos de `minimum` (tablas redondeadas a enteros)."""
    return {sc: max(enfen[sc] / base[sc], minimum) for sc in SCENARIOS}


def build_adjustment(
    bulletins: Sequence[Bulletin], base: dict[str, float], downloaded_on: date
) -> pd.DataFrame:
    """Tabla enfen_adjustment (status, scenario, multiplier, source, downloaded_on)."""
    probs: dict[Status, dict[Scenario, float]] = {}
    sources: dict[Status, str] = {}
    for status in ("inactive", "alert"):
        selected = [b for b in bulletins if b.status == status and b.probabilities]
        probs[status], summers = average_by_summer(selected)
        sources[status] = (
            f"{SOURCE}: tabla de magnitudes de El Niño costero (Niño 1+2) de {len(selected)}"
            f" comunicados en estado {status}, veranos {', '.join(map(str, summers))};"
            f" ÷ probabilidad base ICEN; multiplicador mínimo {MIN_MULTIPLIER}"
        )
    probs["watch"] = {sc: (probs["inactive"][sc] + probs["alert"][sc]) / 2 for sc in SCENARIOS}
    sources["watch"] = (
        "supuesto: ningún comunicado de vigilancia trae tabla; promedio de las"
        " probabilidades de inactive y alert ÷ probabilidad base ICEN"
    )
    rows = [
        {
            "status": status,
            "scenario": sc,
            "enfen_probability": round(probs[status][sc], 4),
            "base_probability": base[sc],
            "multiplier": round(multipliers(probs[status], base)[sc], 4),
            "source": sources[status],
            "downloaded_on": downloaded_on,
        }
        for status in STATUSES
        for sc in SCENARIOS
    ]
    return pd.DataFrame(rows)


# --- salidas --------------------------------------------------------------------------


def current_bulletin(bulletins: Sequence[Bulletin]) -> Bulletin:
    """El comunicado vigente: el de fecha más reciente."""
    return max(bulletins, key=lambda b: (b.issued_on, b.kind == "official", b.number))


def fallback_status(b: Bulletin) -> dict[str, Any]:
    """Estado vigente con la forma de app.db.enfen.CurrentEnfenStatus."""
    return {
        "status": b.status,
        "expected_magnitude": b.expected_magnitude,
        "source": b.label,
        "issued_on": b.issued_on.isoformat(),
        "changed_in_demo": False,
    }


def bulletins_frame(
    parsed: Sequence[tuple[str, Bulletin]], urls: dict[str, dict[str, str]], downloaded_on: date
) -> pd.DataFrame:
    """Un comunicado por fila, del más antiguo al más reciente."""
    rows: list[dict[str, Any]] = []
    for slug, b in sorted(parsed, key=lambda x: (x[1].issued_on, x[1].number)):
        probs = b.probabilities or {}
        rows.append(
            {
                "bulletin": b.label,
                "number": b.number,
                "year": b.year,
                "kind": b.kind,
                "issued_on": b.issued_on,
                "status_text": b.status_text,
                "alert_event": b.event,
                "status": b.status,
                "expected_magnitude": b.expected_magnitude,
                "target_summer": b.target_summer,
                **{f"prob_{c}": round(probs[c], 4) if probs else None for c in CATEGORIES},
                "page_url": urls[slug]["page_url"],
                "pdf_url": urls[slug]["pdf_url"],
                "source": SOURCE,
                "downloaded_on": downloaded_on,
            }
        )
    return pd.DataFrame(rows)


# --- descarga -------------------------------------------------------------------------


def fetch_bytes(url: str) -> bytes:
    if not url.startswith(_ALLOWED_PREFIXES):
        raise ValueError(f"URL inesperada: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "uwuntu-etl"})  # noqa: S310
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310  (dominio comprobado)
                return r.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("inalcanzable")


def parse_collection(page: str) -> dict[str, str]:
    """Página de la colección → slug → URL de la página del comunicado."""
    return {slug: f"{GOB_PE}{path}" for path, slug in _ITEM_LINK.findall(page)}


def parse_pdf_link(page: str) -> str | None:
    """Enlace al PDF en la página de un comunicado (no la vista previa)."""
    m = _PDF_LINK.search(page)
    return m.group(0) if m else None


def download(raw_dir: Path) -> dict[str, dict[str, str]]:
    """Baja la colección completa a raw_dir (reusa los PDF ya bajados ese día)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    items: dict[str, str] = {}
    for sheet in range(1, 50):
        url = COLLECTION_URL + (f"?sheet={sheet}" if sheet > 1 else "")
        new = {
            k: v
            for k, v in parse_collection(fetch_bytes(url).decode("utf-8", "replace")).items()
            if k not in items
        }
        if not new:
            break
        items.update(new)
    logger.info("%d comunicados en la colección", len(items))
    index: dict[str, dict[str, str]] = {}
    for slug, page_url in sorted(items.items()):
        pdf_url = parse_pdf_link(fetch_bytes(page_url).decode("utf-8", "replace"))
        if pdf_url is None:
            logger.warning("Sin PDF: %s", page_url)
            continue
        index[slug] = {"page_url": page_url, "pdf_url": pdf_url}
        path = raw_dir / f"{slug}.pdf"
        if not path.exists():
            path.write_bytes(fetch_bytes(pdf_url))
            time.sleep(0.3)  # sin apuro: es un portal del Estado
    (raw_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))
    return index


def read_pdf(path: Path) -> tuple[str, list[list[list[str | None]]]]:
    """Texto y tablas de un PDF con pdfplumber (grupo etl)."""
    pdfplumber = importlib.import_module("pdfplumber")  # no se instala en CI
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        tables = [t for page in pdf.pages for t in page.extract_tables()]
    return text, tables


def _latest_raw_dir() -> Path:
    dirs = sorted(p for p in (DATA_DIR / "raw").glob("enfen_bulletins_*") if p.is_dir())
    if not dirs:
        raise SystemExit("No hay copia en data/raw/: corre el script sin --offline")
    return dirs[-1]


def _base_probabilities() -> dict[str, float]:
    base = pd.read_parquet(DATA_DIR / "processed" / "base_probabilities.parquet")
    return dict(zip(base["scenario"], base["probability"].astype(float), strict=True))


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL de los comunicados oficiales del ENFEN")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.offline:
        raw_dir = _latest_raw_dir()
        downloaded_on = date.fromisoformat(raw_dir.name.removeprefix("enfen_bulletins_"))
        urls: dict[str, dict[str, str]] = json.loads((raw_dir / "index.json").read_text())
    else:
        downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
        raw_dir = DATA_DIR / "raw" / f"enfen_bulletins_{downloaded_on.isoformat()}"
        urls = download(raw_dir)

    parsed: list[tuple[str, Bulletin]] = []
    for slug in urls:
        text, tables = read_pdf(raw_dir / f"{slug}.pdf")
        parsed.append((slug, parse_bulletin(text, tables, slug)))
    bulletins = [b for _, b in parsed]

    current = current_bulletin(bulletins)
    adjustment = build_adjustment(bulletins, _base_probabilities(), downloaded_on)
    frame = bulletins_frame(parsed, urls, downloaded_on)

    frame.to_parquet(DATA_DIR / "processed" / "enfen_bulletins.parquet", index=False)
    adjustment.to_parquet(DATA_DIR / "processed" / "enfen_adjustment.parquet", index=False)
    fallback = DATA_DIR / "fallback" / "enfen_status.json"
    fallback.write_text(json.dumps(fallback_status(current), ensure_ascii=False, indent=2) + "\n")

    with_table = frame["prob_neutral"].notna().sum()
    logger.info("%d comunicados leídos (%d con tabla de probabilidades)", len(frame), with_table)
    logger.info(
        "Vigente: %s, %s → %s, magnitud %s",
        current.label,
        current.issued_on,
        current.status,
        current.expected_magnitude,
    )
    for status, scenario, mult in adjustment[["status", "scenario", "multiplier"]].itertuples(
        index=False
    ):
        logger.info("  %-8s %-13s %.3f", status, scenario, mult)


if __name__ == "__main__":
    main()
