"""Esquemas de las evaluaciones guardadas: historial, detalle y flujo del plan B.

Regla 5 de AGENTS.md: el plan B se ofrece con la simulación y se aplica solo si el
cliente lo acepta y el asesor lo confirma. La API solo registra esas decisiones.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import InputModel, OutputModel, Probability
from app.schemas.schedules import ScheduleRequest, SchedulesResponse, TrafficLight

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


# ---------------------------------------------------------------------------------
# Historial de evaluaciones
# ---------------------------------------------------------------------------------


class EvaluationSummaryModel(OutputModel):
    """Una evaluación en el historial, sin los cronogramas (para listar)."""

    id: UUID
    created_at: datetime
    advisor_id: UUID | None = Field(
        description="Asesor que la hizo; null solo con AUTH_REQUIRED=false"
    )
    advisor_name: str | None = Field(
        description="Nombre del asesor (perfiles.nombre), para el gerente; null si su perfil "
        "no tiene nombre (mostrar el id corto). Es dato del personal de la Caja: nunca va al LLM"
    )
    advisor_agency: str | None = Field(
        description="Agencia del asesor (perfiles.agencia); null si no la tiene"
    )
    business_type: str = Field(description="Id del giro")
    business_type_name: str
    zone: str = Field(description="Id de la zona")
    zone_name: str
    region: str
    amount: float | None = Field(description="Monto en soles; null si no se pudo leer")
    term_months: int | None = Field(description="Plazo en meses; null si no se pudo leer")
    recommended_kind: Literal["fixed", "seasonal", "seasonal_plan_b"] = Field(
        description="Cronograma recomendado, el del resumen del asesor (puede ser fixed si la "
        "cuota fija atrasa claramente menos). En evaluaciones sin resumen: seasonal_plan_b si "
        "trae oferta de plan B y, si no, seasonal"
    )
    p_late_weighted: Probability | None = Field(
        description="Probabilidad de atraso ponderada del cronograma recomendado"
    )
    light: TrafficLight | None = Field(
        description="Semáforo por p_late_weighted con los umbrales de la API (POLICY_AMBER_P_LATE "
        "y POLICY_RED_P_LATE): sin el récord ni la alerta temprana, que solo están en el "
        "detalle; null si no hay probabilidad de atraso"
    )
    plan_b_status: PlanBStatus
    has_plan_b_offer: bool
    demo_data: bool = Field(description="Se calculó con datos de demostración")


class EvaluationAdvisorModel(OutputModel):
    """Un asesor con evaluaciones a la vista del gerente (para filtrar el historial)."""

    id: UUID
    name: str | None = Field(description="perfiles.nombre; null si no tiene (usar el id corto)")
    agency: str | None = Field(description="perfiles.agencia; null si no la tiene")
    evaluations: int = Field(description="Evaluaciones guardadas a la vista del gerente")


class EvaluationAdvisorList(OutputModel):
    """Asesores con evaluaciones, por nombre (los sin nombre al final)."""

    advisors: list[EvaluationAdvisorModel]
    region: str | None = Field(
        description="Región a la que se limita la lista (gerente regional); null si no se limita"
    )


class EvaluationListResponse(OutputModel):
    """Una página del historial, de la más reciente a la más antigua."""

    items: list[EvaluationSummaryModel]
    limit: int
    offset: int
    next_offset: int | None = Field(
        description="offset de la página siguiente; null si es la última"
    )
    region: str | None = Field(
        description="Región a la que se limita la lista (gerente regional); null si no se limita"
    )


class EvaluationDetailResponse(OutputModel):
    """La evaluación guardada: la solicitud y la respuesta de `POST /schedules`."""

    summary: EvaluationSummaryModel
    request: ScheduleRequest | None = Field(
        description="Cuerpo de POST /schedules; null si se guardó con una versión anterior "
        "del contrato que ya no se puede leer (ver notices)"
    )
    response: SchedulesResponse | None = Field(
        description="Respuesta de POST /schedules; null si se guardó con una versión anterior "
        "del contrato que ya no se puede leer (ver notices)"
    )
    notices: list[str]
