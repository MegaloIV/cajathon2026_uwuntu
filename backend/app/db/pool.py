"""Pool de conexiones a Supabase (PostgreSQL) con psycopg.

La API nunca depende de Supabase para arrancar: si no hay `DATABASE_URL`, si
`OFFLINE_MODE=true` o si la base no responde, sigue funcionando con los datos de
respaldo (regla 9 de AGENTS.md).
"""

import logging

from psycopg import Connection
from psycopg.rows import TupleRow
from psycopg_pool import ConnectionPool

from app.config import Settings

logger = logging.getLogger(__name__)

Pool = ConnectionPool[Connection[TupleRow]]

# Segundos máximos para conectar o para conseguir una conexión libre del pool. Corto a
# propósito: en la demo es mejor responder con el respaldo que dejar al asesor esperando.
TIMEOUT_S = 5.0


def create_pool(settings: Settings) -> Pool | None:
    """Pool que se conecta en segundo plano, o None si la API trabaja sin Supabase."""
    if settings.offline_mode or settings.database_url is None:
        logger.info("Sin Supabase (OFFLINE_MODE o DATABASE_URL vacía): se usan datos de respaldo")
        return None
    pool = Pool(
        conninfo=settings.database_url.get_secret_value(),
        min_size=settings.db_pool_min,
        max_size=settings.db_pool_max,
        kwargs={
            "autocommit": True,
            "connect_timeout": int(TIMEOUT_S),
            "application_name": "uwuntu-api",
        },
        timeout=TIMEOUT_S,
        open=False,
        name="supabase",
    )
    pool.open(wait=False)  # no bloquea el arranque si Supabase no responde
    return pool
