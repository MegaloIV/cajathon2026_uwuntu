"""Probabilidad de cada escenario climático según el estado vigente del ENFEN."""

from math import isfinite

from app.domain.contract import SCENARIOS, DataContext, EnfenStatus


def scenario_probabilities(status: EnfenStatus, ctx: DataContext) -> dict[str, float]:
    """base_probabilities × enfen_adjustment[status], normalizado para que sume 1."""
    if status not in ctx.enfen_adjustment:
        raise ValueError(f"Estado ENFEN sin ajuste en el contexto: {status!r}")
    adjustment = ctx.enfen_adjustment[status]
    weights = {sc: ctx.base_probabilities[sc] * adjustment[sc] for sc in SCENARIOS}
    invalid = sorted(sc for sc, w in weights.items() if not isfinite(w) or w < 0)
    if invalid:
        raise ValueError(f"Probabilidad base ajustada no finita o negativa: {invalid}")
    total = sum(weights.values())
    if not isfinite(total) or total <= 0:
        raise ValueError("Las probabilidades base ajustadas suman cero")
    return {sc: weight / total for sc, weight in weights.items()}
