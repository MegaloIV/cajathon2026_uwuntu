import pytest

from app.domain.escenarios import probabilidades_escenarios
from app.domain.tipos import ESCENARIOS

NINO = ("nino_fuerte", "nino_extraordinario")


@pytest.mark.parametrize("estado", ["no_activo", "vigilancia", "alerta"])
def test_suma_uno_y_cubre_todos_los_escenarios(ctx, estado):
    probs = probabilidades_escenarios(estado, ctx)
    assert set(probs) == set(ESCENARIOS)
    assert sum(probs.values()) == pytest.approx(1.0)
    assert all(0 <= p <= 1 for p in probs.values())


def test_sin_ajuste_devuelve_la_base(ctx):
    probs = probabilidades_escenarios("no_activo", ctx)
    for esc in ESCENARIOS:
        assert probs[esc] == pytest.approx(ctx.prob_base[esc])


def test_alerta_sube_el_nino(ctx):
    base = probabilidades_escenarios("no_activo", ctx)
    alerta = probabilidades_escenarios("alerta", ctx)
    for esc in NINO:
        assert alerta[esc] > base[esc]
    assert alerta["normal"] < base["normal"]


def test_estado_desconocido(ctx):
    with pytest.raises(ValueError):
        probabilidades_escenarios("emergencia", ctx)  # type: ignore[arg-type]
