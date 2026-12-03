"""Estado ENFEN vigente: en memoria para cada cálculo, guardado en Supabase.

Al arrancar se carga el último de Supabase; si no hay base, no responde o la tabla
está vacía, se usa el de respaldo. `PUT /enfen/status` lo cambia (punto 2 de la demo):
primero en memoria, para que el recálculo nunca dependa de internet, y después en
Supabase.
"""

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from threading import Lock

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

SaveFn = Callable[[CurrentEnfenStatus], None]


class EnfenStore:
    """Guarda el estado vigente; seguro entre los hilos de la API."""

    def __init__(self, initial: CurrentEnfenStatus, save: SaveFn | None = None) -> None:
        self._status = initial
        self._save = save
        self._lock = Lock()

    def current(self) -> CurrentEnfenStatus:
        with self._lock:
            return self._status

    def update(
        self, status: EnfenStatus, magnitude: Magnitude | None, today: date
    ) -> CurrentEnfenStatus:
        """Cambia el estado desde la demo y devuelve el nuevo.

        Si no se puede guardar en Supabase, el cambio vale igual en memoria.
        """
        with self._lock:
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
    return EnfenStore(current, save), []
