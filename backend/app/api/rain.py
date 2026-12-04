"""Señal de lluvia de la temporada en la respuesta de la API (solo informativa).

Convierte la `RainConfirmation` cargada al arrancar (`datasets/zone_rainfall_current.py`) en
el esquema de la respuesta y en los textos para el asesor y el sustento del comité. Nada de
esto entra al motor: las cuotas y la oferta del plan B no cambian.
"""

from app.datasets.zone_rainfall_current import RainConfirmation
from app.schemas.rain import RainConfirmationModel

_PRODUCTS = {"final": "CHIRPS final", "preliminary": "CHIRPS preliminar"}
_ONLY_INFORMATIVE = (
    "Es solo informativo: el plan B se habilita con el aviso del ENFEN y se aplica solo si el "
    "cliente lo acepta."
)


def rain_model(signal: RainConfirmation | None) -> RainConfirmationModel | None:
    """La señal en el esquema de la respuesta."""
    if signal is None:
        return None
    return RainConfirmationModel(
        season=signal.season,
        last_month=signal.last_month,
        season_ratio_to_date=signal.season_ratio_to_date,
        cumulative_ratio=signal.cumulative_ratio,
        threshold=signal.threshold,
        confirmed=signal.confirmed,
        confirmed_month=signal.confirmed_month,
        product=signal.product,  # pyright: ignore[reportArgumentType]  # Pydantic valida el valor
        arid_coast=signal.arid_coast,
    )


def rain_notice(signal: RainConfirmation | None) -> str | None:
    """Aviso para el asesor si la zona tiene impacto confirmado por lluvia; None si no."""
    if signal is None or not signal.confirmed or signal.cumulative_ratio is None:
        return None
    return (
        f"Impacto confirmado por lluvia en la zona (temporada {signal.season}, hasta "
        f"{signal.last_month}): lo acumulado desde enero va en {signal.cumulative_ratio:.2f} veces "
        f"lo normal (umbral {signal.threshold:.2f}). {_ONLY_INFORMATIVE}"
    )


def rain_summary(signal: RainConfirmation | None) -> str | None:
    """Frase para el sustento del comité, con o sin confirmación; None sin dato."""
    if signal is None:
        return None
    source = _PRODUCTS.get(signal.product, signal.product)
    since_january = (
        f"; desde enero, {signal.cumulative_ratio:.2f} veces (umbral {signal.threshold:.2f})"
        if signal.cumulative_ratio is not None
        else ""
    )
    verdict = (
        "impacto confirmado por lluvia"
        if signal.confirmed
        else "impacto todavía sin confirmar por lluvia"
    )
    return (
        f"Lluvia de la temporada {signal.season} en la zona ({source}, hasta "
        f"{signal.last_month}): {signal.season_ratio_to_date:.2f} veces lo normal desde "
        f"noviembre{since_january}; {verdict}. {_ONLY_INFORMATIVE}"
    )
