"""Backtest de cartera con los tres cronogramas del motor."""

from collections import Counter
from dataclasses import replace

from app.domain.contract import (
    DataContext,
    EnfenStatus,
    LoanRequest,
    Parameters,
    PortfolioResult,
    PortfolioScheduleResult,
    Scenario,
    ScheduleType,
)
from app.domain.engine import generate_schedules
from app.domain.metrics import lender_pv


def _classify_seasonal_notice(notice: str) -> str | None:
    """Clasifica los textos del optimizador sin conservar montos ni porcentajes."""
    if notice.startswith("Se relajó ε de "):
        return "se relajó ε"
    if notice.startswith("Ningún cronograma es pagable en "):
        return "solo cumple la regla de capacidad"
    if notice.startswith(
        ("El crédito supera la capacidad de pago", "El excedente del hogar no alcanza para pagar")
    ):
        return "el crédito supera la capacidad de pago"
    if notice == "No hay cronograma estacional que cumpla las reglas: se usa el fijo.":
        return "se usó el cronograma fijo"
    return None


def simulate_portfolio(
    portfolio: list[LoanRequest],
    scenario: Scenario,
    status: EnfenStatus,
    ctx: DataContext,
    p: Parameters,
    n_paths: int = 200,
) -> PortfolioResult:
    """Agrega atraso esperado, refinanciaciones evitadas y VP de clientes válidos.

    Se usan 200 trayectorias por defecto para acelerar la cartera, reemplazando
    n_paths sin modificar los parámetros originales. El atraso es una proporción
    de clientes, sin ponderar por monto; la presión de pago se agrega igual. Se
    supone que todo atraso termina en refinanciamiento si no se ajusta el cronograma;
    se redondea la suma de las reducciones positivas por cliente. En escenarios
    adversos, el plan B supone disparador y aceptación del cliente: esta simulación no
    aplica cambios.
    """
    if n_paths <= 0:
        raise ValueError("El número de trayectorias debe ser positivo")
    kinds: tuple[ScheduleType, ...] = ("fixed", "seasonal", "seasonal_plan_b")
    late = dict.fromkeys(kinds, 0.0)
    pressure = dict.fromkeys(kinds, 0.0)
    avoided = dict.fromkeys(kinds, 0.0)
    pv = dict.fromkeys(kinds, 0.0)
    parameters = replace(p, n_paths=n_paths)
    n_clients = missing_data = other_invalid = 0
    notice_counts: Counter[str] = Counter()
    for req in portfolio:
        try:
            result = generate_schedules(req, status, ctx, parameters)
        except ValueError:
            if req.business_type not in ctx.seasonality or req.zone not in ctx.zone_exposure:
                missing_data += 1
            else:
                other_invalid += 1
            continue
        n_clients += 1
        fixed = next(s for s in result.schedules if s.kind == "fixed")
        for schedule in result.schedules:
            kind = schedule.kind
            late[kind] += schedule.p_late[scenario]
            pressure[kind] += schedule.p_payment_pressure[scenario]
            avoided[kind] += max(0.0, fixed.p_late[scenario] - schedule.p_late[scenario])
            if kind == "seasonal_plan_b" and scenario != "normal" and schedule.plan_b is not None:
                pv[kind] += lender_pv(
                    [value for _, value in schedule.plan_b.installments_if_accepted],
                    req.annual_rate,
                )
            else:
                pv[kind] += schedule.lender_pv
        notice_counts.update(
            {
                category
                for notice in result.notices
                if (category := _classify_seasonal_notice(notice))
            }
        )
    notices = [
        f"{count} {'cliente' if count == 1 else 'clientes'}: {category}"
        for category, count in sorted(notice_counts.items())
    ]
    skipped = missing_data + other_invalid
    if skipped:
        notices.append(
            f"Se omitieron {skipped} clientes con datos inválidos "
            f"(sin datos de giro o zona: {missing_data}; otros datos inválidos: {other_invalid})."
        )
    if not n_clients:
        notices.append("La cartera no contiene clientes válidos para simular.")
    return PortfolioResult(
        scenario=scenario,
        n_clients=n_clients,
        results=[
            PortfolioScheduleResult(
                kind=kind,
                pct_late=late[kind] / n_clients if n_clients else 0.0,
                refinancings_avoided=round(avoided[kind]),
                total_lender_pv=pv[kind],
                pct_payment_pressure=pressure[kind] / n_clients if n_clients else 0.0,
            )
            for kind in kinds
        ],
        notices=notices,
    )
