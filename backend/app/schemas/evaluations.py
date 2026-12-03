"""Esquemas del flujo del plan B de una evaluación (ofrecido, aceptado, confirmado).

Regla 5 de AGENTS.md: el plan B se ofrece con la simulación y se aplica solo si el
cliente lo acepta y el asesor lo confirma. La API solo registra esas decisiones.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import InputModel, OutputModel

PlanBStatus = Literal["not_offered", "offered", "accepted", "rejected", "confirmed", "reverted"]
PlanBAction = Literal["offer", "accept", "reject", "confirm", "revert"]


class PlanBActionRequest(InputModel):
    """Lo que hizo el asesor o lo que decidió el cliente."""

    action: PlanBAction = Field(
        description="offer: el asesor envía la simulación; accept/reject: respuesta del "
        "cliente; confirm: el asesor confirma después de revisar el sobreendeudamiento; "
        "revert: el cliente ya no quiere el cambio y vuelve el cronograma original",
        examples=["offer"],
    )
    note: str | None = Field(
        default=None,
        max_length=500,
        description="Nota opcional del asesor (sin nombres, DNI ni RUC)",
        examples=["Simulación enviada por WhatsApp"],
    )


class PlanBChangeModel(OutputModel):
    from_status: PlanBStatus
    to_status: PlanBStatus
    changed_by: UUID | None = Field(
        description="Usuario que hizo el cambio; null solo con AUTH_REQUIRED=false"
    )
    note: str | None
    changed_at: datetime


class PlanBStateResponse(OutputModel):
    evaluation_id: UUID
    status: PlanBStatus
    has_plan_b_offer: bool = Field(
        description="La evaluación trae oferta de plan B (cronograma seasonal_plan_b con "
        "plan_b); sin ella no se puede ofrecer"
    )
    allowed_actions: list[PlanBAction] = Field(
        description="Acciones válidas desde el estado actual (para habilitar los botones)"
    )
    over_indebtedness_reminder: str | None = Field(
        description="Recordatorio de revisar en la central de riesgos los créditos nuevos en "
        "otras entidades; solo con el plan B aceptado o confirmado"
    )
    history: list[PlanBChangeModel] = Field(description="Cambios, del más antiguo al último")
