"""Vista de planificación para el gerente de negocios y los gerentes regionales."""

from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.auth import CurrentUserDep, require_manager
from app.api.deps import (
    CatalogDep,
    ContextDep,
    DataNoticesDep,
    EnfenDep,
    ParametersDep,
    PolicyDep,
    PortfolioDep,
    PortfolioIdsDep,
    PortfolioNoticesDep,
    RainConfirmationsDep,
    ZoneActivityDep,
)
from app.api.rain import rain_model
from app.api.region import allows, region_notice, region_zones
from app.api.responses import FORBIDDEN, error
from app.datasets.context import LoadedData
from app.datasets.zone_activity import ZoneActivity
from app.datasets.zone_rainfall_current import rain_for
from app.domain.collection import prioritize_collection, zone_month_risk
from app.domain.contract import LoanRequest
from app.domain.planning import (
    PERU_CAMPAIGNS,
    campaign_shares,
    lending_targets,
    monthly_lending_base,
    plan_zones as plan,
)
from app.schemas.common import CatalogId, RequestMonth
from app.schemas.planning import (
    CollectionLoanModel,
    CollectionResponse,
    PlanningResponse,
    PlanningRow,
)

# Vista de gerencia: solo gerentes (api/auth.py).
router = APIRouter(
    prefix="/planning",
    tags=["planning"],
    dependencies=[Depends(require_manager)],
    responses=FORBIDDEN,
)

_LIMA = ZoneInfo("America/Lima")


def _current_month() -> str:
    today = datetime.now(tz=_LIMA)
    return f"{today.year:04d}-{today.month:02d}"


def _shares(
    portfolio: list[LoanRequest], catalog: LoadedData, activity: dict[str, ZoneActivity]
) -> dict[str, dict[str, float]]:
    """Por campaña, el peso de sus giros en cada zona (cartera; sin cartera, padrón SUNAT)."""
    sector_of = {t.id: t.sector for t in catalog.business_types}
    mix = {z: a.top3 for z, a in activity.items()}
    return {c.id: campaign_shares(portfolio, sector_of, c, mix) for c in PERU_CAMPAIGNS}


@router.get("/zones", responses=error(status.HTTP_404_NOT_FOUND, "Zona desconocida"))
def plan_zones(
    portfolio: PortfolioDep,
    ctx: ContextDep,
    enfen: EnfenDep,
    p: ParametersDep,
    policy: PolicyDep,
    data_notices: DataNoticesDep,
    portfolio_notices: PortfolioNoticesDep,
    rain: RainConfirmationsDep,
    catalog: CatalogDep,
    activity: ZoneActivityDep,
    user: CurrentUserDep,
    start: Annotated[
        RequestMonth | None, Query(description="Primer mes; por defecto, el actual")
    ] = None,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
    zone: Annotated[CatalogId | None, Query(description="Filtrar una zona")] = None,
) -> PlanningResponse:
    """Riesgo por zona × mes, cartera expuesta y ajuste sugerido de metas y cobranza.

    Usa la cartera vigente y el estado ENFEN actual. Las fórmulas de metas y cobranza
    son supuestos a calibrar con la Caja. En un mes de campaña comercial (Navidad, Fiestas
    Patrias, Día de la Madre, campaña escolar) de una zona con giros de campaña, la meta no
    baja de un piso (0.8 por defecto, `POLICY_CAMPAIGN_FLOOR`) salvo riesgo climático muy
    alto; `target_reason` dice por qué. La meta en
    soles parte de la colocación media mensual de la zona en la cartera.
    `rain_confirmations` agrega, por zona, la lluvia de la temporada frente a lo normal
    (CHIRPS): es informativa y no cambia `risk` ni las metas.
    """
    if start is None:
        start = _current_month()
    scope = region_zones(catalog, user)  # gerente regional: solo su región
    if zone is not None and (zone not in ctx.zone_exposure or not allows(scope, zone)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Zona desconocida: {zone!r}")

    current_status = enfen.current().status
    loans = [loan for loan in portfolio if zone is None or loan.zone == zone]
    year, month = (int(x) for x in start.split("-"))
    rows = plan(loans, current_status, ctx, p, date(year, month, 1), months)
    targets = lending_targets(
        rows,
        p.zone_alert_threshold,
        PERU_CAMPAIGNS,
        _shares(portfolio, catalog, activity),
        floor=policy.campaign_floor,
        very_high=policy.very_high_risk,
        min_share=policy.campaign_min_share,
    )
    base = monthly_lending_base(portfolio)
    rain_day = datetime.now(tz=_LIMA).date()
    signals = {
        z: model
        for z in sorted(ctx.zone_exposure)
        if (zone is None or z == zone)
        and allows(scope, z)
        and (model := rain_model(rain_for(rain, z, rain_day))) is not None
    }
    return PlanningResponse(
        enfen_status=current_status,
        start=start,
        rows=[
            PlanningRow(
                zone=r.zone,
                month=r.month,
                risk=round(r.risk, 4),
                exposed_portfolio=round(r.exposed_portfolio, 2),
                lending_target_factor=round(t.factor, 2),
                collection_weight=round(r.collection_weight, 2),
                campaign=t.campaign,
                target_reason=t.reason,
                base_lending_target=_money(base.get(r.zone)),
                suggested_lending_target=_money(
                    None if r.zone not in base else base[r.zone] * round(t.factor, 2)
                ),
            )
            for r, t in zip(rows, targets, strict=True)
            if (zone is None or r.zone == zone) and allows(scope, r.zone)
        ],
        rain_confirmations=signals,
        notices=[
            "Metas y cobranza: fórmulas propuestas, a calibrar con la Caja.",
            "Meta en soles: colocación media mensual de la zona en los últimos 12 meses de la "
            "cartera vigente (sin los créditos ya pagados).",
            *portfolio_notices,
            *data_notices,
            *region_notice(user),
        ],
    )


def _money(amount: float | None) -> float | None:
    return None if amount is None else round(amount, 2)


@router.get(
    "/collection",
    responses=error(status.HTTP_404_NOT_FOUND, "Zona desconocida"),
)
def collection_priorities(
    portfolio: PortfolioDep,
    portfolio_ids: PortfolioIdsDep,
    ctx: ContextDep,
    enfen: EnfenDep,
    p: ParametersDep,
    policy: PolicyDep,
    portfolio_notices: PortfolioNoticesDep,
    catalog: CatalogDep,
    user: CurrentUserDep,
    zone_id: Annotated[CatalogId, Query(description="Zona de `/catalogs/zones`")],
    month: Annotated[
        RequestMonth | None, Query(description="Mes de cobranza; por defecto, el actual")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=500, description="Cuántos créditos devolver")] = 50,
) -> CollectionResponse:
    """Créditos de la zona con cuota en el mes, priorizados para cobranza.

    Compara la cuota de cada crédito con el excedente esperado del hogar en el mes (escenarios
    climáticos ponderados por el estado ENFEN) y sugiere una acción: llamar antes del
    vencimiento, visitar u ofrecer el plan B (solo en meses de riesgo de la zona; se aplica
    solo si el cliente acepta). Sin nombres, DNI ni RUC: cada crédito va con su id en la
    cartera (`loan_id`, el uuid de `portfolio_loans`) y una referencia corta (`loan_ref`).
    """
    if zone_id not in ctx.zone_exposure or not allows(region_zones(catalog, user), zone_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Zona desconocida: {zone_id!r}")
    month = month or _current_month()
    first_day = date(int(month[:4]), int(month[5:7]), 1)
    current_status = enfen.current().status
    items = prioritize_collection(
        portfolio,
        zone_id,
        first_day,
        current_status,
        ctx,
        p,
        visit_pressure=policy.visit_pressure,
        visit_shortfall=policy.visit_shortfall,
        loan_ids=portfolio_ids,
    )
    return CollectionResponse(
        zone=zone_id,
        month=month,
        enfen_status=current_status,
        zone_risk=round(zone_month_risk(zone_id, first_day, current_status, ctx), 4),
        n_loans=len(items),
        total_balance=round(sum(i.balance for i in items), 2),
        loans=[
            CollectionLoanModel(
                loan_id=i.loan_id,
                loan_ref=i.loan_ref,
                business_type=i.business_type,
                balance=round(i.balance, 2),
                installment=round(i.installment, 2),
                expected_surplus=round(i.expected_surplus, 2),
                p_shortfall=round(i.p_shortfall, 4),
                payment_pressure=round(i.payment_pressure, 4),
                action=i.action,
                reason=i.reason,
            )
            for i in items[:limit]
        ],
        notices=[
            "Prioridad y acciones: supuestos a calibrar con la Caja. La cuota es la del "
            "cronograma fijo.",
            *portfolio_notices,
        ],
    )
