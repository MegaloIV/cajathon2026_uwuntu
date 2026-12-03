"""Cliente del LLM (SDK `anthropic`): se crea una sola vez al arrancar la API.

Sin `LLM_API_KEY` o con `OFFLINE_MODE=true` no hay cliente (`None`) y la API usa sus
respaldos: perfil de ejemplo y explicación por plantilla. La demo no depende del LLM.
"""

from dataclasses import dataclass

import anthropic

from app.config import Settings

# Tiempo máximo de cada llamada, en segundos. Sin reintentos: con el respaldo, al asesor le
# sirve más una respuesta rápida que esperar el doble.
TIMEOUT_SECONDS = 15.0
MAX_RETRIES = 0

# Si el modelo declina por sus políticas, el servidor reintenta con el modelo de respaldo
# que define para ese modelo (en los modelos sin respaldo, la llamada sigue igual).
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass(frozen=True)
class LLM:
    """Cliente del SDK y modelo configurado (`LLM_MODEL`)."""

    client: anthropic.Anthropic
    model: str


class LLMError(Exception):
    """El LLM falló, se pasó del tiempo o devolvió algo inutilizable.

    El mensaje está en español y se puede mostrar al asesor.
    """


def create_llm(settings: Settings) -> LLM | None:
    """Cliente del LLM, o `None` si no hay clave o la API está en modo sin conexión."""
    if settings.offline_mode or settings.llm_api_key is None:
        return None
    api_key = settings.llm_api_key.get_secret_value().strip()
    if not api_key:
        return None
    client = anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES)
    return LLM(client=client, model=settings.llm_model)
