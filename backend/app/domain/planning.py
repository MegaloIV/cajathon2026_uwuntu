"""Planificación mensual de metas y cobranza por zona."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from app.domain.contract import DataContext, EnfenStatus, LoanRequest, Parameters, ZoneMonthPlan
from app.domain.metrics import balances, fixed_installment
from app.domain.scenarios import scenario_probabilities
from app.domain.season import months_in_term


def plan_zones(
    portfolio: list[LoanRequest],
    status: EnfenStatus,
    ctx: DataContext,
    p: Parameters,
    start: date,
    months: int = 12,
) -> list[ZoneMonthPlan]:
    """Una fila por zona y mes, con saldo al inicio del mes según el método francés.

    Las fórmulas de metas y cobranza son supuestos a calibrar con la Caja:
    bajar metas en meses lluviosos de zonas expuestas y dedicar más esfuerzo a
    cobranza, según el mentor. El saldo suma capital vigente, sin multiplicarlo
    por riesgo; fuera del plazo no aporta. El día de start se ignora.
    """
    if months <= 0:
        raise ValueError("El horizonte debe ser de al menos un mes")
    threshold = p.zone_alert_threshold
    if not 0 < threshold < 1:
        raise ValueError("El umbral de alerta debe estar entre cero y uno, sin incluirlos")
    factor = enfen_risk_factor(status, ctx)
    indices, labels = months_in_term(start, months)
    exposure: dict[tuple[str, str], float] = {}
    for req in portfolio:
        if req.zone not in ctx.zone_exposure:
            continue
        installment = fixed_installment(req.amount, req.annual_rate, req.term_months)
        outstanding = balances(req.amount, req.annual_rate, [installment] * req.term_months)
        _, loan_months = months_in_term(req.start_month, req.term_months)
        for month, balance in zip(loan_months, outstanding, strict=True):
            key = (req.zone, month)
            exposure[key] = exposure.get(key, 0.0) + float(balance)
    rows: list[ZoneMonthPlan] = []
    for zone in sorted(ctx.zone_exposure):
        for index, month in zip(indices, labels, strict=True):
            risk = min(1.0, float(ctx.zone_monthly_risk[zone][index]) * factor)
            target = climate_target_factor(risk, threshold)
            rows.append(
                ZoneMonthPlan(
                    zone=zone,
                    month=month,
                    risk=risk,
                    exposed_portfolio=exposure.get((zone, month), 0.0),
                    lending_target_factor=target,
                    collection_weight=0.2 + 0.6 * min(1.0, risk / (2 * threshold)),
                )
            )
    return rows


def enfen_risk_factor(status: EnfenStatus, ctx: DataContext) -> float:
    """Cuánto sube el riesgo de impacto de las zonas con el estado ENFEN frente al inactivo."""
    baseline = 1.0 - scenario_probabilities("inactive", ctx)["normal"]
    if baseline <= 0:
        raise ValueError("El estado inactivo debe tener probabilidad de escenario adverso")
    return (1.0 - scenario_probabilities(status, ctx)["normal"]) / baseline


def climate_target_factor(risk: float, threshold: float) -> float:
    """Meta de colocación por clima: 1.0 bajo el umbral; baja en línea hasta 0.2 con riesgo 1."""
    if risk < threshold:
        return 1.0
    return max(0.2, 1 - 0.8 * (risk - threshold) / (1 - threshold))


# Campañas comerciales (decisión de la entrevista con el mentor: en Lima no bajan la meta en
# Navidad ni en Fiestas Patrias). Supuestos a calibrar con la Caja:
CAMPAIGN_FLOOR = 0.8  # en campaña, la meta no baja de este factor...
VERY_HIGH_RISK = 0.7  # ...salvo que el riesgo de impacto del mes llegue a este valor
COMMERCIAL_SHARE = 0.25  # una zona es "de la campaña" si sus giros de campaña pesan esto


@dataclass(frozen=True)
class Campaign:
    """Campaña comercial: meses del año (1..12) y sectores cuyos giros venden más."""

    id: str
    name: str  # "Campaña escolar"
    months: tuple[int, ...]
    sectors: frozenset[str]
    in_text: str  # cómo se nombra dentro de una frase: "la campaña escolar"


# Calendario de campañas comerciales del Perú (meses del año). Los sectores son los de
# `/catalogs/business-types` (BCRP; "retail" también cubre el comercio de la demostración).
# Navidad y Fiestas Patrias coinciden con las gratificaciones de diciembre y julio. Sin
# campaña agrícola por zona: no hay datos de cosecha por distrito.
PERU_CAMPAIGNS: tuple[Campaign, ...] = (
    Campaign(
        "school",
        "Campaña escolar",
        (2, 3),
        frozenset({"retail", "apparel", "footwear", "printing"}),
        "la campaña escolar",
    ),
    Campaign(
        "mothers_day",
        "Día de la Madre",
        (5,),
        frozenset({"retail", "apparel", "footwear", "bakery"}),
        "el Día de la Madre",
    ),
    Campaign(
        "independence_day",
        "Fiestas Patrias",
        (7,),
        frozenset({"retail", "apparel", "footwear", "bakery", "tourism"}),
        "Fiestas Patrias",
    ),
    Campaign(
        "christmas",
        "Navidad",
        (12,),
        frozenset({"retail", "apparel", "footwear", "bakery"}),
        "Navidad",
    ),
)


@dataclass(frozen=True)
class LendingTarget:
    """Meta de colocación de una zona en un mes, con la campaña y el porqué."""

    factor: float  # 1.0 = meta normal
    campaign: str | None  # nombre de la campaña que aplica a la zona, o None
    reason: str  # razón legible para el gerente


def campaign_target(
    risk: float,
    threshold: float,
    campaign: Campaign | None,
    floor: float = CAMPAIGN_FLOOR,
    very_high: float = VERY_HIGH_RISK,
) -> LendingTarget:
    """Meta del mes: la de clima, con un piso en campaña salvo riesgo climático muy alto."""
    if not 0 < floor <= 1:
        raise ValueError("El piso de campaña debe estar entre cero (sin incluir) y uno")
    climate = climate_target_factor(risk, threshold)
    if campaign is None:
        reason = "Meta normal: riesgo climático bajo" if climate == 1 else "Baja por lluvias"
        return LendingTarget(climate, None, reason)
    name, text = campaign.name, campaign.in_text
    if climate == 1:
        return LendingTarget(1.0, name, f"Se mantiene por {text}")
    if risk >= very_high:
        return LendingTarget(climate, name, f"Baja por lluvias fuertes, aun en {text}")
    if climate < floor:
        return LendingTarget(floor, name, f"Se mantiene por {text}, pese a las lluvias")
    return LendingTarget(climate, name, f"Baja poco por lluvias: se sostiene por {text}")


def campaign_shares(
    portfolio: Sequence[LoanRequest],
    sector_of: Mapping[str, str],
    campaign: Campaign,
    zone_mix: Mapping[str, Sequence[tuple[str, float]]] | None = None,
) -> dict[str, float]:
    """Por zona, qué parte de la cartera (por monto) es de giros que venden en la campaña.

    Una zona sin cartera usa `zone_mix` (giro, participación) si se da, por ejemplo la mezcla
    de giros del padrón SUNAT. Un giro sin sector en `sector_of` no cuenta como de campaña.
    """
    total: dict[str, float] = {}
    selling: dict[str, float] = {}
    for req in portfolio:
        total[req.zone] = total.get(req.zone, 0.0) + req.amount
        if sector_of.get(req.business_type) in campaign.sectors:
            selling[req.zone] = selling.get(req.zone, 0.0) + req.amount
    shares = {zone: selling.get(zone, 0.0) / amount for zone, amount in total.items() if amount}
    for zone, mix in (zone_mix or {}).items():
        if zone not in shares:
            shares[zone] = sum(s for bt, s in mix if sector_of.get(bt) in campaign.sectors)
    return shares


def zone_campaign(
    zone: str,
    month_of_year: int,
    campaigns: Sequence[Campaign],
    shares: Mapping[str, Mapping[str, float]],
    min_share: float = COMMERCIAL_SHARE,
) -> Campaign | None:
    """La campaña del mes que aplica a la zona (la de más peso), o None.

    `shares` es campaña (id) -> zona -> participación, como la de `campaign_shares`.
    """
    best: tuple[float, Campaign] | None = None
    for campaign in campaigns:
        share = shares.get(campaign.id, {}).get(zone, 0.0)
        applies = month_of_year in campaign.months and share >= min_share
        if applies and (best is None or share > best[0]):
            best = (share, campaign)
    return None if best is None else best[1]


def monthly_lending_base(portfolio: Sequence[LoanRequest], months: int = 12) -> dict[str, float]:
    """Colocación media mensual por zona en los últimos `months` meses de la cartera.

    La ventana termina en el último mes con desembolsos de toda la cartera, así que no
    depende del mes que se planifica. Es una aproximación: la cartera vigente no tiene los
    créditos ya pagados, así que subestima la colocación de los créditos cortos.
    """
    if months <= 0:
        raise ValueError("La ventana debe ser de al menos un mes")
    if not portfolio:
        return {}

    def ordinal(d: date) -> int:
        return d.year * 12 + d.month - 1

    last = max(ordinal(req.start_month) for req in portfolio)
    base: dict[str, float] = {}
    for req in portfolio:
        if last - ordinal(req.start_month) < months:
            base[req.zone] = base.get(req.zone, 0.0) + req.amount / months
    return base


def lending_targets(
    rows: Sequence[ZoneMonthPlan],
    threshold: float,
    campaigns: Sequence[Campaign],
    shares: Mapping[str, Mapping[str, float]],
    floor: float = CAMPAIGN_FLOOR,
    very_high: float = VERY_HIGH_RISK,
    min_share: float = COMMERCIAL_SHARE,
) -> list[LendingTarget]:
    """La meta de cada fila de `plan_zones`, con la campaña de su zona y mes, en el mismo orden.

    `shares` es campaña (id) -> zona -> participación de los giros de campaña. `floor`,
    `very_high` y `min_share` son los supuestos de arriba; la API los toma de la configuración.
    """
    return [
        campaign_target(
            row.risk,
            threshold,
            zone_campaign(row.zone, int(row.month[5:7]), campaigns, shares, min_share),
            floor,
            very_high,
        )
        for row in rows
    ]
