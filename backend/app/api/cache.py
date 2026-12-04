"""Caché en memoria con tope (LRU) para lo caro de repetir: el motor y el sustento del comité.

Vale para un solo proceso: cada worker de uvicorn tiene la suya. Es segura entre los hilos de
la API y no crece sin límite: al llegar al tope saca la entrada que lleva más tiempo sin usarse.
Si dos peticiones piden lo mismo a la vez, solo una calcula y la otra espera su resultado
(así el sustento del comité no llama dos veces al LLM).
"""

from collections import OrderedDict
from collections.abc import Callable, Hashable
from threading import Event, Lock


class _Flight:
    """Un cálculo en curso: los que piden lo mismo esperan a que termine."""

    def __init__(self) -> None:
        self.done = Event()
        self.value: object = None
        self.ok = False


class ResultCache[V]:
    """LRU con tope de entradas y un solo cálculo a la vez por clave."""

    def __init__(self, max_entries: int) -> None:
        if max_entries < 1:
            raise ValueError("El tope de la caché debe ser de al menos una entrada")
        self._max = max_entries
        self._entries: OrderedDict[Hashable, V] = OrderedDict()
        self._flights: dict[Hashable, _Flight] = {}
        self._lock = Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def clear(self) -> None:
        """Vacía la caché (p. ej. al cambiar el estado ENFEN). Los cálculos en curso terminan."""
        with self._lock:
            self._entries.clear()

    def get(self, key: Hashable) -> V | None:
        """El valor guardado para `key`, o `None` si no hay (no espera cálculos en curso)."""
        with self._lock:
            if key not in self._entries:
                return None
            self._entries.move_to_end(key)
            return self._entries[key]

    def put(self, key: Hashable, value: V) -> None:
        """Guarda `value` (p. ej. lo que se armó a trozos con streaming) y respeta el tope."""
        with self._lock:
            self._entries[key] = value
            self._entries.move_to_end(key)
            while len(self._entries) > self._max:
                self._entries.popitem(last=False)

    def get_or_compute(
        self,
        key: Hashable,
        compute: Callable[[], V],
        *,
        should_store: Callable[[V], bool] = lambda _: True,
    ) -> V:
        """El valor guardado para `key` o, si no hay, `compute()`.

        Si `compute` falla, el error sube solo a quien lo corrió y no se guarda nada; quien
        esperaba lo intenta de nuevo por su cuenta. `should_store` deja fuera de la caché un
        valor degradado (p. ej. el sustento de plantilla porque el LLM falló).
        """
        while True:
            with self._lock:
                if key in self._entries:
                    self._entries.move_to_end(key)
                    return self._entries[key]
                flight = self._flights.get(key)
                if flight is None:
                    flight = self._flights[key] = _Flight()
                    leader = True
                else:
                    leader = False
            if not leader:
                flight.done.wait()
                if flight.ok:
                    return flight.value  # pyright: ignore[reportReturnType]
                continue
            try:
                value = compute()
            except BaseException:
                with self._lock:
                    del self._flights[key]
                flight.done.set()
                raise
            with self._lock:
                if should_store(value):
                    self._entries[key] = value
                    self._entries.move_to_end(key)
                    while len(self._entries) > self._max:
                        self._entries.popitem(last=False)
                del self._flights[key]
            flight.value, flight.ok = value, True
            flight.done.set()
            return value
