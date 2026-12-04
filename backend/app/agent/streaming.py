"""Texto del LLM a medida que se escribe, con la plantilla de respaldo si algo sale mal.

Lo usan la explicación para el cliente y el sustento para el comité en sus versiones con
streaming. Las validaciones que hoy se hacen sobre el texto completo (por ejemplo, que el
plan B no se presente como automático) solo se pueden hacer al final: si fallan, o si el
LLM se corta a mitad, se manda `TextReplace` con la plantilla y el texto mostrado se cambia.
"""

import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Literal

from app.agent.committee import (
    SYSTEM_PROMPT as COMMITTEE_PROMPT,
    CommitteeFacts,
    build_user_message as committee_message,
    template_report,
)
from app.agent.explanation import (
    SYSTEM_PROMPT as EXPLANATION_PROMPT,
    ScheduleToExplain,
    build_user_message as explanation_message,
    presents_plan_b_as_automatic,
    stream_text,
    template_explanation,
)
from app.agent.llm import LLM, LLMError

logger = logging.getLogger(__name__)

TextOrigin = Literal["llm", "template"]


@dataclass(frozen=True)
class TextDelta:
    """Un trozo más del texto del LLM: se pega al final de lo ya recibido."""

    text: str


@dataclass(frozen=True)
class TextReplace:
    """El texto completo que reemplaza todo lo recibido (la plantilla de respaldo)."""

    text: str


@dataclass(frozen=True)
class TextDone:
    """Fin del texto: el definitivo y de dónde salió."""

    text: str
    origin: TextOrigin


TextEvent = TextDelta | TextReplace | TextDone


def stream_or_template(
    llm: LLM | None,
    system_prompt: str,
    user_message: str,
    fallback: str,
    rejects: Callable[[str], bool],
    what: str,
) -> Iterator[TextEvent]:
    """Trozos del LLM y, al final, `TextDone`; sin LLM o si falla, la plantilla.

    `rejects(texto)` descarta un texto completo que no cumple las reglas (se reemplaza por
    la plantilla). `what` solo nombra el texto en el log. Nunca lanza `LLMError`.
    """
    if llm is None:
        yield TextReplace(fallback)
        yield TextDone(fallback, "template")
        return
    parts: list[str] = []
    try:
        for delta in stream_text(llm, system_prompt, user_message):
            parts.append(delta)
            yield TextDelta(delta)
        text = "".join(parts).strip()
        if not text:
            raise LLMError("el LLM no devolvió texto")
        if rejects(text):
            raise LLMError("el LLM presentó el plan B como automático")
    except LLMError as e:
        logger.warning("%s por plantilla: %s", what, e)
        yield TextReplace(fallback)
        yield TextDone(fallback, "template")
        return
    yield TextDone(text, "llm")


def explanation_events(llm: LLM | None, schedule: ScheduleToExplain) -> Iterator[TextEvent]:
    """La explicación para el cliente, a trozos. `ValueError` (sin cuotas) sale de inmediato."""
    fallback = template_explanation(schedule)
    return stream_or_template(
        llm,
        EXPLANATION_PROMPT,
        explanation_message(schedule),
        fallback,
        presents_plan_b_as_automatic,
        "Explicación",
    )


def committee_events(llm: LLM | None, facts: CommitteeFacts) -> Iterator[TextEvent]:
    """El sustento para el comité, a trozos, con las mismas reglas que `committee_report`."""
    return stream_or_template(
        llm,
        COMMITTEE_PROMPT,
        committee_message(facts),
        template_report(facts),
        presents_plan_b_as_automatic,
        "Sustento para el comité",
    )
