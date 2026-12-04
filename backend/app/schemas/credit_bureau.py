"""Récord del cliente en las centrales de riesgo (calificación SBS agregada)."""

from typing import Literal

from pydantic import Field

from app.schemas.common import InputModel

# Calificación SBS del deudor (Res. SBS 11356-2008): normal, CPP (con problemas potenciales),
# deficiente, dudoso y pérdida.
SbsRating = Literal["normal", "cpp", "deficient", "doubtful", "loss"]
RATING_NAMES: dict[SbsRating, str] = {
    "normal": "Normal",
    "cpp": "CPP (con problemas potenciales)",
    "deficient": "Deficiente",
    "doubtful": "Dudoso",
    "loss": "Pérdida",
}


class CreditBureauModel(InputModel):
    """Récord en las centrales de riesgo (primera variable del experto), que consulta el asesor.

    Solo la calificación agregada: ningún dato que identifique al cliente.
    """

    sbs_rating: SbsRating = Field(
        description="Calificación SBS del cliente: normal, cpp (con problemas potenciales), "
        "deficient (deficiente), doubtful (dudoso) o loss (pérdida)"
    )
    has_overdue_debts: bool = Field(
        default=False, description="Si hoy tiene deudas vencidas en otras entidades"
    )
