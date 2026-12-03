"""Tipos y modelos base compartidos por todos los esquemas de la API."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Month = Annotated[
    str,
    StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    Field(description="Mes en formato YYYY-MM", examples=["2027-01"]),
]
MonthOfYear = Annotated[int, Field(ge=1, le=12, description="Mes del año: 1 = enero")]
Probability = Annotated[float, Field(ge=0.0, le=1.0)]
Soles = Annotated[float, Field(ge=0.0, description="Monto en soles")]


class InputModel(BaseModel):
    """Base de lo que recibe la API: rechaza campos desconocidos (avisa de errores de tipeo)."""

    model_config = ConfigDict(extra="forbid")


class OutputModel(BaseModel):
    """Base de lo que devuelve la API."""


def round_amount(amount: float) -> float:
    """Los montos se redondean a 2 decimales solo al responder."""
    return round(amount, 2)
