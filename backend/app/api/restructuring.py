"""Simulador de reprogramación y refinanciamiento para créditos que ya existen."""

from fastapi import APIRouter, HTTPException, status

from app.api.responses import UNPROCESSABLE
from app.domain.restructuring import simulate_restructuring
from app.schemas.restructuring import (
    RestructuringOptionModel,
    RestructuringRequest,
    RestructuringResponse,
)

router = APIRouter(prefix="/restructuring", tags=["restructuring"])


@router.post("/simulation", responses=UNPROCESSABLE)
def simulate(payload: RestructuringRequest) -> RestructuringResponse:
    """Compara reprogramar y refinanciar, para el cliente y para la Caja.

    Solo simula: nada se aplica sin la solicitud y la aceptación del cliente. Si la
    reprogramación no aplica (p. ej. la cuota no cubre los intereses), devuelve solo el
    refinanciamiento con el motivo en sus avisos.
    """
    try:
        options = simulate_restructuring(
            outstanding_principal=payload.outstanding_principal,
            total_debt=payload.total_debt,
            annual_rate=payload.annual_rate,
            affordable_installment=payload.affordable_installment,
            refinance_term_months=payload.refinance_term_months,
            start_month=payload.start_date(),
            grace_months=payload.grace_months,
            grace_kind=payload.grace_kind,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    return RestructuringResponse(options=[RestructuringOptionModel.from_domain(o) for o in options])
