"""Conversación del asesor con el cliente → perfil del negocio."""

import numpy as np
from fastapi import APIRouter

from app.api.deps import ContextDep
from app.schemas.profile import ClientProfileModel, ProfileRequest, ProfileResponse

router = APIRouter(tags=["profile"])


@router.post("/profile")
def extract_profile(payload: ProfileRequest, ctx: ContextDep) -> ProfileResponse:
    """Extrae el perfil del negocio de la conversación.

    Mock: el agente LLM aún no está conectado. Devuelve un perfil de ejemplo con los
    meses fuertes y flojos del giro (si se indica) para que el asesor lo revise.
    """
    strong_months: list[int] = []
    weak_months: list[int] = []
    factors = ctx.seasonality.get(payload.business_type) if payload.business_type else None
    if factors is not None:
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
        notices=[
            "Perfil de ejemplo: el agente LLM aún no está conectado. Revísalo con el cliente."
        ],
    )
