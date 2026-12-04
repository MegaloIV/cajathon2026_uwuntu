"""Estado ENFEN vigente: en memoria para cada cálculo, guardado en Supabase.

Al arrancar se carga el último de Supabase; si no hay base, no responde o la tabla
está vacía, se usa el de respaldo. `PUT /enfen/status` lo cambia (punto 2 de la demo):
primero en memoria, para que el recálculo nunca dependa de internet, y después en
Supabase.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path
from threading import Lock
from typing import get_args

from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout

from app.db.enfen import CurrentEnfenStatus, Magnitude, fetch_current, insert_status
from app.db.pool import Pool
from app.domain.contract import EnfenStatus

logger = logging.getLogger(__name__)

FALLBACK_NOTICE = (
    "Estado ENFEN de respaldo: Supabase no respondió al arrancar; los cambios quedan "
    "solo en memoria."
)

INVALID_DB_NOTICE = (
    "Estado ENFEN de respaldo: el último guardado en Supabase tiene un estado desconocido."
)

SaveFn = Callable[[CurrentEnfenStatus], None]


def read_fallback_status(data_dir: Path) -> CurrentEnfenStatus | None:
    """Último comunicado ENFEN guardado por `scripts/enfen_bulletins.py`, o None si no hay."""
    path = data_dir / "fallback" / "enfen_status.json"
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise TypeError("El comunicado debe ser un objeto JSON")
        status, magnitude = raw["status"], raw.get("expected_magnitude")
        source = raw["source"]
        if not _is_valid(status, magnitude):
            raise ValueError(f"Estado o magnitud desconocidos: {status!r}, {magnitude!r}")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("El comunicado no dice de dónde sale (source)")
        return CurrentEnfenStatus(
            status=status,
            expected_magnitude=magnitude,
            source=source.strip(),
            issued_on=date.fromisoformat(raw["issued_on"]),
        )
    except (OSError, ValueError, KeyError, TypeError):
        logger.warning("No se pudo leer %s; se usa el estado de demostración", path, exc_info=True)
        return None


def _is_valid(status: object, magnitude: object) -> bool:
    """El estado y la magnitud son de los valores conocidos (la magnitud puede faltar)."""
    known_status = isinstance(status, str) and status in get_args(EnfenStatus)
    known_magnitude = magnitude is None or (
        isinstance(magnitude, str) and magnitude in get_args(Magnitude)
    )
    return known_status and known_magnitude


class EnfenStore:
    """Guarda el estado vigente; seguro entre los hilos de la API."""

    def __init__(self, initial: CurrentEnfenStatus, save: SaveFn | None = None) -> None:
        self._status = initial
        self._save = save
        self._lock = Lock()
        self._version = 0

    def current(self) -> CurrentEnfenStatus:
        with self._lock:
            return self._status

    def current_with_version(self) -> tuple[CurrentEnfenStatus, int]:
        """El estado vigente y su versión, leídos juntos; la versión sube con cada cambio.

        Sirve de llave de las cachés: un resultado calculado con otra versión no se reutiliza.
        """
        with self._lock:
            return self._status, self._version

    def update(
        self, status: EnfenStatus, magnitude: Magnitude | None, today: date
    ) -> CurrentEnfenStatus:
        """Cambia el estado desde la demo y devuelve el nuevo.

        Si no se puede guardar en Supabase, el cambio vale igual en memoria.
        """
        with self._lock:
            self._version += 1
            self._status = replace(
                self._status,
                status=status,
                expected_magnitude=magnitude,
                source="Cambio manual desde la demo",
                issued_on=today,
                changed_in_demo=True,
            )
            new = self._status
        if self._save is not None:
            try:
                self._save(new)
            except (PsycopgError, PoolTimeout):
                logger.warning("No se guardó el estado ENFEN en Supabase", exc_info=True)
        return new


def load_enfen_store(
    pool: Pool | None, fallback: CurrentEnfenStatus
) -> tuple[EnfenStore, list[str]]:
    """Store con el estado vigente de Supabase (o el de respaldo) y los avisos que tocan."""
    if pool is None:
        return EnfenStore(fallback), []

    def save(s: CurrentEnfenStatus) -> None:
        with pool.connection() as conn:
            insert_status(conn, s)

    try:
        with pool.connection() as conn:
            current = fetch_current(conn)
    except (PsycopgError, PoolTimeout):
        logger.warning("Supabase no respondió al cargar el estado ENFEN", exc_info=True)
        return EnfenStore(fallback, save), [FALLBACK_NOTICE]
    if current is None:
        logger.info("enfen_status está vacía: se usa el estado de respaldo")
        return EnfenStore(fallback, save), []
    if not _is_valid(current.status, current.expected_magnitude):
        logger.warning(
            "Estado ENFEN desconocido en Supabase (%r): se usa el de respaldo", current.status
        )
        return EnfenStore(fallback, save), [INVALID_DB_NOTICE]
    return EnfenStore(current, save), []
