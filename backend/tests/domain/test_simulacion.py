from dataclasses import replace

import numpy as np

from app.domain.flujo import excedente_esperado
from app.domain.simulacion import simular_excedente


def test_forma(ctx, parametros, solicitud_zapatero):
    exc = simular_excedente(solicitud_zapatero, ctx, parametros)
    assert exc.shape == (4, parametros.n_trayectorias, 12)


def test_misma_semilla_mismo_resultado(ctx, parametros, solicitud_zapatero):
    a = simular_excedente(solicitud_zapatero, ctx, parametros)
    b = simular_excedente(solicitud_zapatero, ctx, parametros)
    np.testing.assert_array_equal(a, b)


def test_otra_semilla_otro_resultado(ctx, parametros, solicitud_zapatero):
    a = simular_excedente(solicitud_zapatero, ctx, parametros)
    b = simular_excedente(solicitud_zapatero, ctx, replace(parametros, seed=7))
    assert not np.array_equal(a, b)


def test_media_converge_al_flujo_esperado(ctx, parametros, solicitud_zapatero):
    p = replace(parametros, n_trayectorias=20_000)
    media = simular_excedente(solicitud_zapatero, ctx, p).mean(axis=1)
    esperado = excedente_esperado(solicitud_zapatero, ctx)
    ingreso = solicitud_zapatero.perfil.ingreso_mensual_tipico
    np.testing.assert_allclose(media, esperado, atol=0.02 * ingreso)


def test_nino_da_menos_excedente_que_normal(ctx, parametros, solicitud_zapatero):
    exc = simular_excedente(solicitud_zapatero, ctx, parametros)
    assert exc[3].mean() < exc[0].mean()
