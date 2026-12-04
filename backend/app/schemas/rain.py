"""Esquema de la señal "impacto confirmado por lluvia" (planificación y plan B)."""

from typing import Literal

from pydantic import Field

from app.schemas.common import EchoedOutputModel, Month

RainProduct = Literal["final", "preliminary"]


class RainConfirmationModel(EchoedOutputModel):
    """Lluvia de la temporada en una zona frente a lo normal (CHIRPS v3.0, 1991-2020).

    Es solo informativa: no cambia las cuotas ni la oferta del plan B. El disparador sigue
    siendo la alerta del ENFEN o la emergencia en la zona, y el plan B se aplica solo si el
    cliente lo acepta.
    """

    season: str = Field(
        max_length=16, description="Temporada de noviembre a abril, p. ej. `2026-2027`"
    )
    last_month: Month = Field(description="Último mes con dato de lluvia")
    season_ratio_to_date: float = Field(
        ge=0, description="Lluvia desde noviembre ÷ lo normal del mismo período (1.0 = normal)"
    )
    cumulative_ratio: float | None = Field(
        ge=0,
        description="Lo mismo desde enero (la medida del umbral); null antes de enero",
    )
    threshold: float = Field(
        gt=0, description="Veces lo normal que confirman el impacto: 2.0 costa árida, 1.75 resto"
    )
    confirmed: bool = Field(
        description="`true` si al cierre de febrero, marzo o abril el acumulado desde enero "
        "llegó al umbral: impacto confirmado por lluvia"
    )
    confirmed_month: Month | None = Field(description="Primer cierre que llegó al umbral")
    product: RainProduct = Field(
        description="CHIRPS del último mes: `final` o `preliminary` (puede cambiar un poco)"
    )
    arid_coast: bool = Field(
        description="Costa árida: CHIRPS subestima el cociente, así que es una señal relativa"
    )
