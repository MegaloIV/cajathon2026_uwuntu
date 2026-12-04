"""Los avisos técnicos del motor llegan al asesor en lenguaje simple."""

from app.schemas.schedules import _plain_notice


def test_relaxed_epsilon_is_explained_without_jargon():
    text = _plain_notice(
        "Se relajó ε de 0.10 a 0.50 porque no había cronograma pagable con el valor original."
    )
    assert "ε" not in text
    assert "pagar" in text


def test_other_notices_pass_through():
    assert _plain_notice("Datos de demostración") == "Datos de demostración"
