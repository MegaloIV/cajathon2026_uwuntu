"""Respuestas `text/event-stream` (SSE) para el texto del LLM que llega a trozos.

Eventos que manda la API (el `data` de cada uno es JSON):

- `facts` (solo el sustento para el comité): las cifras, antes que el texto.
- `delta` `{"text"}`: un trozo más del texto; se pega al final de lo recibido.
- `replace` `{"text"}`: el texto completo que reemplaza lo recibido (la plantilla, si el LLM
  falló, se cortó o su texto no cumplió las reglas).
- `done` `{"text", "origin"}`: el texto definitivo y de dónde salió (`llm` o `template`).
"""

import json
from collections.abc import Iterable, Iterator
from typing import Any

from fastapi import status
from fastapi.responses import StreamingResponse
from fastapi.sse import format_sse_event

from app.agent.streaming import TextDelta, TextDone, TextEvent, TextReplace

# Sin caché ni búfer en proxys (Nginx, Caddy, Cloud Run): cada trozo sale apenas se escribe.
_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

# Cada evento: `event` con su nombre y `data` con un JSON (ver el docstring del módulo).
_EVENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["event", "data"],
    "properties": {
        "event": {"type": "string", "enum": ["facts", "delta", "replace", "done"]},
        "data": {"type": "string", "contentMediaType": "application/json"},
    },
}

# Para `responses=` de la ruta. La ruta usa `response_class=StreamingResponse` (sin tipo de
# contenido propio) para que los errores (401, 422…) sigan documentados como JSON, que es lo
# que son; el tipo `text/event-stream` lo pone `event_stream` en cada respuesta.
EVENT_STREAM_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_200_OK: {
        "description": (
            "Eventos SSE: `delta` {text}, `replace` {text} y al final `done` {text, origin}; "
            "el sustento para el comité manda antes `facts` con sus cifras"
        ),
        "content": {"text/event-stream": {"itemSchema": _EVENT_SCHEMA}},
    },
}


def sse(event: str, data: object) -> bytes:
    """Un evento SSE con `data` en JSON (una sola línea)."""
    return format_sse_event(event=event, data_str=json.dumps(data, ensure_ascii=False))


def text_sse(events: Iterable[TextEvent]) -> Iterator[bytes]:
    """Los eventos del texto (`delta`, `replace`, `done`) en formato SSE."""
    for event in events:
        match event:
            case TextDelta(text=text):
                yield sse("delta", {"text": text})
            case TextReplace(text=text):
                yield sse("replace", {"text": text})
            case TextDone(text=text, origin=origin):
                yield sse("done", {"text": text, "origin": origin})


def event_stream(chunks: Iterator[bytes]) -> StreamingResponse:
    """Respuesta `text/event-stream` que manda cada evento apenas está listo.

    No es `fastapi.sse.EventSourceResponse` a propósito: con esa clase FastAPI espera un
    endpoint generador, y aquí el endpoint valida todo antes (para responder 422) y recién
    después devuelve el stream.
    """
    return StreamingResponse(chunks, media_type="text/event-stream", headers=_HEADERS)
