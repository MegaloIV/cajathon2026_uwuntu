"""Probabilidad de cada escenario climático según el estado vigente del ENFEN."""

from app.domain.tipos import ESCENARIOS, ContextoDatos, EstadoEnfen


def probabilidades_escenarios(estado: EstadoEnfen, ctx: ContextoDatos) -> dict[str, float]:
    """prob_base × ajuste_enfen[estado], normalizado para que sume 1."""
    if estado not in ctx.ajuste_enfen:
        raise ValueError(f"Estado ENFEN sin ajuste en el contexto: {estado!r}")
    ajuste = ctx.ajuste_enfen[estado]
    pesos = {esc: ctx.prob_base[esc] * ajuste[esc] for esc in ESCENARIOS}
    total = sum(pesos.values())
    if total <= 0:
        raise ValueError("Las probabilidades base ajustadas suman cero")
    return {esc: peso / total for esc, peso in pesos.items()}
