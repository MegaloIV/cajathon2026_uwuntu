import numpy as np
import pytest

from app.domain.metricas import (
    costo_total_cliente,
    cuota_fija,
    intereses_mes,
    saldos,
    tasa_mensual,
    vp_caja,
)

# Caso calculado a mano: S/ 15 000, TEA 35 %, 12 meses.
#   r = 1.35^(1/12) − 1 = 0.0253241
#   cuota = 15 000 · r / (1 − 1.35⁻¹) = 1465.18
MONTO, TEA, PLAZO = 15_000.0, 0.35, 12


def test_tasa_mensual_equivale_a_la_tea():
    assert tasa_mensual(TEA) == pytest.approx(0.0253241, abs=1e-7)
    assert (1 + tasa_mensual(TEA)) ** 12 == pytest.approx(1 + TEA)


def test_cuota_fija_caso_a_mano():
    assert cuota_fija(MONTO, TEA, PLAZO) == pytest.approx(1465.18, abs=0.01)


def test_cuota_fija_con_tasa_cero():
    assert cuota_fija(1_200.0, 0.0, 12) == pytest.approx(100.0)


@pytest.mark.parametrize(("monto", "plazo"), [(0.0, 12), (-1.0, 12), (1_000.0, 0)])
def test_cuota_fija_rechaza_entradas_invalidas(monto, plazo):
    with pytest.raises(ValueError):
        cuota_fija(monto, TEA, plazo)


def test_vp_del_fijo_a_la_tea_es_el_monto():
    cuotas = [cuota_fija(MONTO, TEA, PLAZO)] * PLAZO
    assert vp_caja(cuotas, TEA) == pytest.approx(MONTO, abs=1e-6)


def test_vp_baja_si_se_paga_mas_tarde():
    fija = cuota_fija(MONTO, TEA, PLAZO)
    adelantado = np.full(PLAZO, fija)
    atrasado = adelantado.copy()
    atrasado[0] -= 500.0
    atrasado[-1] += 500.0
    assert vp_caja(atrasado, TEA) < vp_caja(adelantado, TEA)


def test_costo_total_cliente():
    fija = cuota_fija(MONTO, TEA, PLAZO)
    assert costo_total_cliente([fija] * PLAZO) == pytest.approx(17_582.13, abs=0.01)


def test_saldos_del_fijo_terminan_en_cero():
    fija = cuota_fija(MONTO, TEA, PLAZO)
    s = saldos(MONTO, TEA, [fija] * PLAZO)
    assert s[0] == MONTO
    # saldo final tras la última cuota
    assert s[-1] * (1 + tasa_mensual(TEA)) - fija == pytest.approx(0.0, abs=1e-6)


def test_intereses_mes():
    assert intereses_mes(MONTO, TEA) == pytest.approx(MONTO * 0.0253241, abs=0.01)
