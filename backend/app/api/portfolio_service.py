"""Clientes de la cartera ya evaluados: caché, procesos en paralelo y precálculo.

El motor no depende del escenario: evaluar los 600 clientes cuesta lo mismo (varios segundos)
para cualquiera de los cuatro. Tampoco depende del estado ENFEN: este solo pondera los
escenarios (`p_late_weighted`), que la cartera no usa; ella toma el de cada escenario. Por eso
se evalúa una vez, con un estado fijo, y cada escenario, con o sin filtro de zona, solo agrega.
Cambia únicamente con los parámetros y la cartera (`tests/api/test_portfolio_cache.py` vigila
que el ENFEN siga sin influir).
Cada cliente se calcula igual (misma semilla) en el proceso que sea y los resultados se juntan
en el orden de la cartera, así que paralelizar no cambia ni el último decimal.
"""

import logging
import multiprocessing
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from threading import Lock, Thread

from app.api.cache import ResultCache
from app.domain.contract import DataContext, EnfenStatus, LoanRequest, Parameters
from app.domain.portfolio import ClientOutcome, evaluate_clients

logger = logging.getLogger(__name__)

CACHE_ENTRIES = 8  # estados ENFEN y parámetros distintos a la vez: pocos
# El resultado por cliente no depende del ENFEN: se evalúa siempre con este estado.
REFERENCE_STATUS: EnfenStatus = "inactive"
MIN_CLIENTS_PER_CHUNK = 25  # con menos clientes no vale la pena repartir


class PortfolioService:
    """Evalúa la cartera una vez por estado ENFEN y parámetros, y reparte el trabajo."""

    def __init__(self, workers: int = 0) -> None:
        self._cache: ResultCache[list[ClientOutcome]] = ResultCache(CACHE_ENTRIES)
        self._workers = max(0, workers)
        self._pool: ProcessPoolExecutor | None = None
        self._pool_lock = Lock()

    def cached_entries(self) -> int:
        """Cuántas evaluaciones guardadas hay (para las pruebas y el diagnóstico)."""
        return len(self._cache)

    def clear(self) -> None:
        """Olvida lo guardado (p. ej. al cambiar el estado ENFEN)."""
        self._cache.clear()

    def close(self) -> None:
        with self._pool_lock:
            pool, self._pool = self._pool, None
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)

    def outcomes(
        self, portfolio: Sequence[LoanRequest], ctx: DataContext, p: Parameters
    ) -> list[ClientOutcome]:
        """Un resultado por cliente, en el orden de la cartera; no se debe modificar."""
        key = (repr(portfolio), p)
        return self._cache.get_or_compute(key, lambda: self._evaluate(portfolio, ctx, p))

    def warm(self, portfolio: Sequence[LoanRequest], ctx: DataContext, p: Parameters) -> None:
        """Deja la cartera evaluada en segundo plano, sin bloquear al que llama."""

        def run() -> None:
            try:
                self.outcomes(portfolio, ctx, p)
            except Exception:
                logger.warning("No se pudo precalcular la cartera", exc_info=True)

        Thread(target=run, name="portfolio-warm", daemon=True).start()

    def _evaluate(
        self, portfolio: Sequence[LoanRequest], ctx: DataContext, p: Parameters
    ) -> list[ClientOutcome]:
        n_chunks = min(self._workers * 2, len(portfolio) // MIN_CLIENTS_PER_CHUNK)
        if self._workers < 2 or n_chunks < 2:
            return evaluate_clients(portfolio, REFERENCE_STATUS, ctx, p)
        size = -(-len(portfolio) // n_chunks)
        chunks = [portfolio[i : i + size] for i in range(0, len(portfolio), size)]
        try:
            pool = self._get_pool()
            futures = [pool.submit(evaluate_clients, c, REFERENCE_STATUS, ctx, p) for c in chunks]
            return [outcome for f in futures for outcome in f.result()]
        except (BrokenProcessPool, OSError, RuntimeError):
            logger.warning(
                "Procesos de la cartera no disponibles; se calcula en uno solo", exc_info=True
            )
            self._workers = 0
            self.close()
            return evaluate_clients(portfolio, REFERENCE_STATUS, ctx, p)

    def _get_pool(self) -> ProcessPoolExecutor:
        with self._pool_lock:
            if self._pool is None:
                # "spawn": no hereda los hilos ni el estado de la API (fork con hilos puede
                # trabarse); los procesos se crean una vez y se reutilizan.
                self._pool = ProcessPoolExecutor(
                    max_workers=self._workers, mp_context=multiprocessing.get_context("spawn")
                )
            return self._pool
