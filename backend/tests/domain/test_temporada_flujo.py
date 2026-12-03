from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.flujo import (
    caida_por_escenario,
    excedente_esperado,
    ingreso_negocio_esperado,
)
from app.domain.temporada import factores_mensuales, meses_del_plazo
from app.domain.tipos import PerfilCliente


def test_meses_del_plazo_cruza_el_anio():
    idx, etiquetas = meses_del_plazo(date(2026, 11, 1), 4)
    assert idx.tolist() == [10, 11, 0, 1]
    assert etiquetas == ["2026-11", "2026-12", "2027-01", "2027-02"]


def _perfil(**cambios) -> PerfilCliente:
    base = PerfilCliente([], [], [], 5_000.0, 2_000.0)
    return replace(base, **cambios)


def test_sin_info_del_cliente_se_usa_el_giro(ctx):
    f = factores_mensuales(_perfil(), ctx.estacionalidad["calzado"])
    np.testing.assert_allclose(f, ctx.estacionalidad["calzado"])


def test_meses_declarados_mueven_el_perfil(ctx):
    giro = ctx.estacionalidad["calzado"]
    f = factores_mensuales(_perfil(meses_fuertes=[6], meses_flojos=[1]), giro)
    assert f[5] > giro[5]  # junio sube
    assert f[0] < giro[0]  # enero baja
    assert f.mean() == pytest.approx(1.0)


def test_meses_sin_ingreso_quedan_en_cero(ctx):
    f = factores_mensuales(_perfil(meses_sin_ingreso=[8, 9, 10]), ctx.estacionalidad["agricultura"])
    assert np.all(f[[7, 8, 9]] == 0)
    assert f[f > 0].mean() == pytest.approx(1.0)


def test_mes_fuera_de_rango(ctx):
    with pytest.raises(ValueError):
        factores_mensuales(_perfil(meses_fuertes=[13]), ctx.estacionalidad["calzado"])


def test_escenario_normal_sin_golpe(ctx, solicitud_zapatero):
    caida = caida_por_escenario(solicitud_zapatero, ctx)
    assert caida.shape == (4, 12)
    assert np.all(caida[0] == 0)
    # cada escenario golpea al menos tanto como el anterior
    assert np.all(np.diff(caida, axis=0) >= 0)


def test_zona_poco_expuesta_recibe_menos_golpe(ctx, solicitud_zapatero):
    alta = caida_por_escenario(solicitud_zapatero, ctx)
    baja = caida_por_escenario(replace(solicitud_zapatero, zona="trujillo_cercado"), ctx)
    assert baja.sum() < alta.sum()


def test_golpe_cae_en_temporada_de_lluvias(ctx, solicitud_zapatero):
    caida = caida_por_escenario(solicitud_zapatero, ctx)[2]  # nino_fuerte, ene..dic
    assert caida[[5, 6, 7, 8]].sum() == 0  # junio a setiembre sin lluvias
    assert caida[1] > 0  # febrero


def test_excedente_incluye_otros_ingresos_del_hogar(ctx, solicitud_zapatero):
    con_hogar = replace(
        solicitud_zapatero,
        perfil=replace(solicitud_zapatero.perfil, otros_ingresos_hogar=800.0),
    )
    diff = excedente_esperado(con_hogar, ctx) - excedente_esperado(solicitud_zapatero, ctx)
    np.testing.assert_allclose(diff, 800.0)


def test_ingreso_negocio_esperado(ctx, solicitud_zapatero):
    ingreso = ingreso_negocio_esperado(solicitud_zapatero, ctx)
    assert ingreso.shape == (12,)
    assert ingreso.mean() == pytest.approx(6_000.0)
