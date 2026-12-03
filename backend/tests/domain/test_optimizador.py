import itertools
import time
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.metricas import cuota_fija, vp_caja
from app.domain.motor import generar_cronogramas
from app.domain.optimizador import cuota_minima
from app.domain.tipos import PerfilCliente, Solicitud
from tests.conftest import ESTACIONALIDAD, EXPOSICION_ZONA


def _cuotas(crono) -> np.ndarray:
    return np.array([c for _, c, _ in crono.cuotas])


def _verificar_reglas(res, sol, p):
    assert [c.tipo for c in res.cronogramas] == [
        "fijo",
        "estacional",
        "estacional_plan_b",
    ]
    fijo = res.cronogramas[0]
    c_min = cuota_minima(_cuotas(fijo)[0])
    for crono in res.cronogramas:
        cuotas = _cuotas(crono)
        assert cuotas.size == sol.plazo_meses
        assert crono.vp_caja >= fijo.vp_caja - 1e-9
        assert crono.vp_caja >= sol.monto - 1e-6
        assert np.all(cuotas >= c_min - 1e-9)
        assert (
            crono.costo_total_cliente <= (1 + p.tope_costo_total) * fijo.costo_total_cliente + 1e-6
        )
        assert 0 <= crono.p_atraso_ponderada <= 1


@pytest.mark.parametrize(("giro", "zona"), list(itertools.product(ESTACIONALIDAD, EXPOSICION_ZONA)))
@pytest.mark.parametrize("estado", ["no_activo", "alerta"])
def test_reglas_en_todos_los_giros_y_zonas(ctx, parametros, solicitud_zapatero, giro, zona, estado):
    sol = replace(solicitud_zapatero, giro=giro, zona=zona)
    res = generar_cronogramas(sol, estado, ctx, parametros)
    _verificar_reglas(res, sol, parametros)


def test_vp_del_fijo_es_el_monto(ctx, parametros, solicitud_zapatero):
    res = generar_cronogramas(solicitud_zapatero, "alerta", ctx, parametros)
    fijo = res.cronogramas[0]
    assert fijo.vp_caja == pytest.approx(solicitud_zapatero.monto, abs=0.5)
    assert _cuotas(fijo)[0] == pytest.approx(
        cuota_fija(solicitud_zapatero.monto, solicitud_zapatero.tea, 12), abs=0.01
    )


def test_estacional_sigue_la_temporada(ctx, parametros, solicitud_zapatero):
    res = generar_cronogramas(solicitud_zapatero, "no_activo", ctx, parametros)
    est = _cuotas(res.cronogramas[1])
    # meses fuertes del zapatero (ene–mar) pagan más que los flojos (jun, ago, set)
    assert est[[0, 1, 2]].mean() > est[[5, 7, 8]].mean()


def test_estacional_baja_el_atraso_en_escenario_normal(ctx, parametros, solicitud_zapatero):
    res = generar_cronogramas(solicitud_zapatero, "no_activo", ctx, parametros)
    fijo, est = res.cronogramas[0], res.cronogramas[1]
    assert est.p_atraso["normal"] < fijo.p_atraso["normal"]


def test_cambiar_enfen_cambia_las_probabilidades(ctx, parametros, solicitud_zapatero):
    a = generar_cronogramas(solicitud_zapatero, "no_activo", ctx, parametros)
    b = generar_cronogramas(solicitud_zapatero, "alerta", ctx, parametros)
    assert b.escenarios["nino_fuerte"] > a.escenarios["nino_fuerte"]
    assert b.cronogramas[0].p_atraso_ponderada > a.cronogramas[0].p_atraso_ponderada


def test_caso_ajustado_relaja_y_avisa(ctx, parametros, solicitud_zapatero):
    # excedente apenas por encima de la cuota fija: con ε = 0.10 no hay solución
    perfil = replace(solicitud_zapatero.perfil, ingreso_mensual_tipico=4_300.0)
    sol = replace(solicitud_zapatero, perfil=perfil)
    res = generar_cronogramas(sol, "no_activo", ctx, parametros)
    assert res.avisos
    _verificar_reglas(res, sol, parametros)


def test_agricola_con_meses_sin_ingreso(ctx, parametros):
    sol = Solicitud(
        giro="agricultura",
        zona="la_esperanza",
        monto=10_000.0,
        plazo_meses=12,
        tea=0.30,
        mes_inicio=date(2027, 1, 1),
        perfil=PerfilCliente(
            meses_fuertes=[4, 5],
            meses_flojos=[],
            meses_sin_ingreso=[8, 9, 10],
            ingreso_mensual_tipico=5_000.0,
            gastos_fijos=1_500.0,
            otros_ingresos_hogar=1_200.0,
        ),
    )
    res = generar_cronogramas(sol, "vigilancia", ctx, parametros)
    _verificar_reglas(res, sol, parametros)


def test_tiempo_con_36_meses(ctx, parametros, solicitud_zapatero):
    sol = replace(solicitud_zapatero, plazo_meses=36, monto=40_000.0)
    inicio = time.perf_counter()
    res = generar_cronogramas(sol, "alerta", ctx, parametros)
    assert time.perf_counter() - inicio < 5.0
    assert len(res.cronogramas[1].cuotas) == 36
    assert vp_caja(_cuotas(res.cronogramas[1]), sol.tea) >= sol.monto - 1e-6
