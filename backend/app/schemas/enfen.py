"""Esquemas del estado ENFEN y de las probabilidades de los escenarios."""

from datetime import date
from typing import Literal

from app.domain.contract import EnfenStatus, Scenario
from app.schemas.common import InputModel, OutputModel, Probability

Magnitude = Literal["weak", "moderate", "strong", "extraordinary"]


class EnfenStatusResponse(OutputModel):
    status: EnfenStatus
    expected_magnitude: Magnitude | None
    source: str
    issued_on: date
    changed_in_demo: bool


class EnfenStatusUpdate(InputModel):
    """Solo para la demo: fuerza el estado para mostrar el recálculo en pantalla."""

    status: EnfenStatus
    expected_magnitude: Magnitude | None = None


class ScenariosResponse(OutputModel):
    enfen_status: EnfenStatus
    probabilities: dict[Scenario, Probability]
