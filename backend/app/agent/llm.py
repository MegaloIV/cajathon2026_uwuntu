"""Cliente del LLM: se crea una sola vez al arrancar la API.

Dos proveedores, según la clave (`LLM_PROVIDER=auto`) o lo que se fije en la variable:

- **Claude** (SDK `anthropic`): claves `sk-ant-…`.
- **Compatible con OpenAI Chat Completions** (p. ej. Devlum, https://devlum.ai/apidocs):
  claves `sk-dl-…` o cualquier proveedor con `LLM_BASE_URL`. Se llama con `httpx`.

Sin `LLM_API_KEY` o con `OFFLINE_MODE=true` no hay cliente (`None`) y la API usa sus
respaldos: perfil de ejemplo y explicación por plantilla. La demo no depende del LLM.
"""

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Literal

import anthropic
import httpx
from pydantic import BaseModel

from app.config import Settings

logger = logging.getLogger(__name__)

# Tiempo máximo por defecto de cada llamada, en segundos (`LLM_TIMEOUT_SECONDS`): el sustento
# para el comité tarda unos 25 s con Devlum. Sin reintentos: con el respaldo, al asesor le sirve
# más una respuesta que esperar el doble.
TIMEOUT_SECONDS = 45.0
MAX_RETRIES = 0

# Si el modelo declina por sus políticas, el servidor reintenta con el modelo de respaldo
# que define para ese modelo (en los modelos sin respaldo, la llamada sigue igual).
FALLBACK_BETA = "server-side-fallback-2026-07-01"

DEFAULT_OPENAI_BASE_URL = "https://api.devlum.ai/v1"

Provider = Literal["anthropic", "openai"]


@dataclass(frozen=True)
class LLM:
    """Cliente del proveedor configurado y modelo (`LLM_MODEL`).

    `client` es el SDK de Claude; `compat`, el cliente HTTP del proveedor compatible con
    OpenAI. Solo uno de los dos está definido.
    """

    client: anthropic.Anthropic | None
    model: str
    compat: httpx.Client | None = None

    @property
    def provider(self) -> Provider:
        return "openai" if self.compat is not None else "anthropic"

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
        if self.compat is not None:
            self.compat.close()


class LLMError(Exception):
    """El LLM falló, se pasó del tiempo o devolvió algo inutilizable.

    El mensaje está en español y se puede mostrar al asesor.
    """


class LLMTimeoutError(LLMError):
    """El LLM no respondió a tiempo."""


class LLMUnavailableError(LLMError):
    """El proveedor no respondió o respondió con un error HTTP."""


def provider_for(settings: Settings, api_key: str) -> Provider:
    """Proveedor a usar: el fijado en `LLM_PROVIDER` o, con "auto", el que indica la clave."""
    if settings.llm_provider != "auto":
        return settings.llm_provider
    if api_key.startswith("sk-ant-"):
        return "anthropic"
    if api_key.startswith("sk-dl-") or settings.llm_base_url:
        return "openai"
    return "anthropic"


def create_llm(settings: Settings) -> LLM | None:
    """Cliente del LLM, o `None` si no hay clave o la API está en modo sin conexión."""
    if settings.offline_mode or settings.llm_api_key is None:
        return None
    api_key = settings.llm_api_key.get_secret_value().strip()
    if not api_key:
        return None
    if provider_for(settings, api_key) == "openai":
        compat = httpx.Client(
            base_url=(settings.llm_base_url or DEFAULT_OPENAI_BASE_URL).rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=settings.llm_timeout_seconds,
        )
        return LLM(client=None, model=settings.llm_model, compat=compat)
    client = anthropic.Anthropic(
        api_key=api_key, timeout=settings.llm_timeout_seconds, max_retries=MAX_RETRIES
    )
    return LLM(client=client, model=settings.llm_model)


def compat_complete(llm: LLM, system_prompt: str, user_message: str, max_tokens: int) -> str:
    """Texto del proveedor compatible con OpenAI (`POST /chat/completions`).

    Lanza `LLMTimeoutError`, `LLMUnavailableError` o `LLMError` (respuesta cortada o vacía).
    """
    if llm.compat is None:
        raise LLMError("el LLM no es compatible con OpenAI")
    body: dict[str, Any] = {
        "model": llm.model,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    }
    try:
        response = llm.compat.post("/chat/completions", json=body)
    except httpx.TimeoutException as e:
        raise LLMTimeoutError("el LLM se pasó del tiempo") from e
    except httpx.HTTPError as e:
        raise LLMUnavailableError("sin conexión con el LLM") from e
    if response.status_code >= 400:
        # El cuerpo de error ({"error": {"message": ...}}) no se registra: puede repetir el
        # mensaje enviado. Basta el código para diagnosticar (401 clave, 402 saldo, 404 modelo).
        raise LLMUnavailableError(f"el LLM respondió con error {response.status_code}")
    try:
        choice = response.json()["choices"][0]
        finish_reason = choice.get("finish_reason")
        content = choice["message"].get("content")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        raise LLMError("respuesta del LLM con un formato inesperado") from e
    if finish_reason not in (None, "stop"):
        raise LLMError(f"respuesta incompleta del LLM (finish_reason={finish_reason})")
    text = _content_text(content)
    if not text:
        raise LLMError("el LLM no devolvió texto")
    return text


def compat_stream(
    llm: LLM, system_prompt: str, user_message: str, max_tokens: int
) -> Iterator[str]:
    """Trozos de texto del proveedor compatible con OpenAI, a medida que llegan.

    Pide `"stream": true` y lee el SSE de Chat Completions: líneas `data: {json}` con
    `choices[0].delta.content` y el cierre `data: [DONE]`. Lanza `LLMTimeoutError`,
    `LLMUnavailableError` o `LLMError` (respuesta cortada), también a mitad del texto.
    """
    if llm.compat is None:
        raise LLMError("el LLM no es compatible con OpenAI")
    body: dict[str, Any] = {
        "model": llm.model,
        "max_tokens": max_tokens,
        "stream": True,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    }
    try:
        with llm.compat.stream("POST", "/chat/completions", json=body) as response:
            if response.status_code >= 400:
                # Como en `compat_complete`: el cuerpo de error no se lee ni se registra.
                raise LLMUnavailableError(f"el LLM respondió con error {response.status_code}")
            finished = False
            for line in response.iter_lines():
                chunk = _sse_data(line)
                if chunk is None:
                    continue
                if chunk == "[DONE]":
                    finished = True
                    break
                text, finish_reason = _stream_chunk(chunk)
                if text:
                    yield text
                if finish_reason is not None:
                    if finish_reason != "stop":
                        raise LLMError(
                            f"respuesta incompleta del LLM (finish_reason={finish_reason})"
                        )
                    finished = True
            if not finished:
                raise LLMError("el LLM cortó la respuesta antes de terminar")
    except httpx.TimeoutException as e:
        raise LLMTimeoutError("el LLM se pasó del tiempo") from e
    except httpx.HTTPError as e:
        raise LLMUnavailableError("sin conexión con el LLM") from e


def _sse_data(line: str) -> str | None:
    """El contenido de una línea `data:` del SSE; `None` para el resto (comentarios, eventos)."""
    if not line.startswith("data:"):
        return None
    return line[len("data:") :].strip() or None


def _stream_chunk(data: str) -> tuple[str, str | None]:
    """Texto y `finish_reason` de un trozo del stream de Chat Completions."""
    try:
        chunk = json.loads(data)
    except ValueError as e:
        raise LLMError("trozo del LLM con un formato inesperado") from e
    if not isinstance(chunk, dict):
        raise LLMError("trozo del LLM con un formato inesperado")
    if "error" in chunk:
        # Igual que con los errores HTTP: el detalle no se registra.
        raise LLMUnavailableError("el LLM respondió con un error a mitad del texto")
    choices = chunk.get("choices") or []
    if not choices:  # p. ej. el trozo final con `usage`
        return "", None
    try:
        choice = choices[0]
        delta = choice.get("delta") or {}
        return _delta_text(delta.get("content")), choice.get("finish_reason")
    except (AttributeError, TypeError) as e:
        raise LLMError("trozo del LLM con un formato inesperado") from e


def _delta_text(content: object) -> str:
    """El texto de un trozo, sin recortar espacios: se pega con el anterior."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def compat_parse[T: BaseModel](
    llm: LLM, system_prompt: str, user_message: str, output_format: type[T], max_tokens: int
) -> T:
    """Objeto validado del proveedor compatible con OpenAI.

    Su documentación no describe `response_format`, así que el esquema va en el prompt y la
    respuesta se valida con Pydantic (lanza `pydantic.ValidationError` si no cumple).
    """
    schema = json.dumps(output_format.model_json_schema(), ensure_ascii=False)
    system = (
        f"{system_prompt}\n\nResponde solo con un objeto JSON válido, sin texto antes ni "
        f"después y sin bloques de código, que cumpla este esquema JSON:\n{schema}"
    )
    text = compat_complete(llm, system, user_message, max_tokens)
    return output_format.model_validate_json(_json_object(text))


def _content_text(content: object) -> str:
    """El contenido puede venir como texto o como lista de partes `{type: "text", text}`."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        ]
        return " ".join(p.strip() for p in parts).strip()
    return ""


def _json_object(text: str) -> str:
    """El objeto JSON de la respuesta, aunque el modelo lo envuelva en ``` o en texto."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else text
