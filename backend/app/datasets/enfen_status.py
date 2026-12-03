"""Estado ENFEN vigente en memoria.

La API lo lee en cada cálculo y `PUT /enfen/status` lo cambia (punto 2 de la demo).
En el bloque 1 se guarda también en Supabase y se carga al arrancar.
"""

from dataclasses import dataclass, replace
from datetime import date
from threading import Lock
from typing import Literal

from app.domain.contract import EnfenStatus

Magnitude = Literal["weak", "moderate", "strong", "extraordinary"]


@dataclass(frozen=True)
class CurrentEnfenStatus:
    status: EnfenStatus
    expected_magnitude: Magnitude | None
    source: str
    issued_on: date
    changed_in_demo: bool = False


class EnfenStore:
    """Guarda el estado vigente; seguro entre los hilos de la API."""

    def __init__(self, initial: CurrentEnfenStatus) -> None:
        self._status = initial
        self._lock = Lock()

    def current(self) -> CurrentEnfenStatus:
        with self._lock:
            return self._status

    def update(
        self, status: EnfenStatus, magnitude: Magnitude | None, today: date
    ) -> CurrentEnfenStatus:
        """Cambia el estado desde la demo y devuelve el nuevo."""
        with self._lock:
            self._status = replace(
                self._status,
                status=status,
                expected_magnitude=magnitude,
                source="Cambio manual desde la demo",
                issued_on=today,
                changed_in_demo=True,
            )
            return self._status
