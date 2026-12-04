"""Conversación del asesor con el cliente → perfil del negocio."""

import numpy as np
from fastapi import APIRouter, HTTPException, status

from app.agent.cycle import today_in_lima
from app.agent.deps import LLMDep
from app.agent.llm import LLMError
from app.agent.profile import extract_profile as extract_profile_with_llm
from app.api.deps import CatalogDep, ContextDep
from app.domain.contract import DataContext
from app.schemas.common import ErrorResponse
from app.schemas.profile import ClientProfileModel, ProfileRequest, ProfileResponse

router = APIRouter(tags=["profile"])

LLM_NOTICE = (
    "Perfil extraído por el asistente a partir de la conversación. Revísalo con el cliente."
)
DEMO_NOTICE = (
    "Perfil de ejemplo: el asistente (LLM) no está configurado. Revísalo con el cliente o "
    "complétalo con el formulario."
)


@router.post(
    "/profile",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "El asistente falló o se pasó del tiempo: usar el formulario manual",
        }
    },
)
def extract_profile(
    payload: ProfileRequest, ctx: ContextDep, llm: LLMDep, catalog: CatalogDep
) -> ProfileResponse:
    """Extrae el perfil del negocio y del hogar de la conversación.

    Con el LLM configurado, `origin: "llm"`, y además el préstamo que pidió el cliente, lo
    que declaró de sus deudas y el giro del catálogo, si la conversación los dice (el LLM solo
    los copia; nunca decide el monto, el plazo ni la cuota). Si falla o se pasa del tiempo,
    503 con un mensaje en español para que el frontend muestre el formulario manual. Sin
    LLM, un perfil de ejemplo (`origin: "demo"`) con la temporada del giro si se indica.
    """
    if llm is None:
        return _demo_profile(payload.business_type, ctx)
    names = {g.id: g.name for g in catalog.business_types}
    business_type = payload.business_type
    try:
        extraction = extract_profile_with_llm(
            llm,
            payload.conversation,
            names.get(business_type or "", business_type),
            today_in_lima(),
            business_types=names,
            selected_business_type=business_type,
        )
    except LLMError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e
    return ProfileResponse(
        profile=extraction.profile,
        origin="llm",
        notices=[LLM_NOTICE, *extraction.advisor_notes],
        loan_request=extraction.loan_request,
        credit_bureau=extraction.credit_bureau,
        business_type=extraction.business_type,
    )


def _demo_profile(business_type: str | None, ctx: DataContext) -> ProfileResponse:
    """Perfil de ejemplo con los meses fuertes y flojos del giro (si se conoce)."""
    strong_months: list[int] = []
    weak_months: list[int] = []
    factors = ctx.seasonality.get(business_type) if business_type else None
    if factors is not None and np.ptp(factors) > 0:  # temporada plana: no hay meses que marcar
        order = np.argsort(factors)
        weak_months = sorted(int(i) + 1 for i in order[:3])
        strong_months = sorted(int(i) + 1 for i in order[-3:])
    return ProfileResponse(
        profile=ClientProfileModel(
            strong_months=strong_months,
            weak_months=weak_months,
            no_income_months=[],
            typical_monthly_income=6_000.0,
            fixed_expenses=2_500.0,
            other_household_income=0.0,
            other_debt_payments=0.0,
        ),
        origin="demo",
        notices=[DEMO_NOTICE],
    )
