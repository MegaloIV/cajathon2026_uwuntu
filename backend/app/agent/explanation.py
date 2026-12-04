"""Cronograma elegido → explicación en lenguaje simple para el cliente (LLM).

El LLM solo explica las cifras que ya calculó el optimizador: no cambia ni propone cuotas
(regla 3). El plan B siempre se explica como una oferta que el cliente decide (regla 5).
Si no hay LLM o falla, la explicación sale de la plantilla de `template.py`.
"""

import logging
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

import anthropic

from app.agent import template
from app.agent.anonymize import anonymize
from app.agent.llm import FALLBACK_BETA, LLM, LLMError, compat_complete, compat_stream
from app.domain.contract import GraceType, ScheduleType

logger = logging.getLogger(__name__)

MAX_TOKENS = 4096

ExplanationOrigin = Literal["llm", "template"]

SYSTEM_PROMPT = """\
Le explicas a un cliente microempresario de una caja municipal del Perú el cronograma de \
pagos de su crédito. Escribe en español sencillo y cercano, tuteándolo, como le hablaría su \
asesor.

Reglas:
- Usa solo las cifras del cronograma que recibes, con los montos en soles ("S/") y los meses \
por su nombre. No cambies, recalcules ni propongas cuotas, montos o plazos: ya están decididos.
- Explica cuántas cuotas paga y de qué mes a qué mes, y cuánto paga en total. Si las cuotas \
cambian, di en qué meses paga más y en cuáles menos, y por qué: paga más cuando su negocio \
vende más.
- Si hay período de gracia, explica que en esos meses no paga nada (gracia total) o paga solo \
los intereses (gracia parcial).
- Si el cronograma trae plan B, explícalo como una oferta de reserva: si el ENFEN declara \
alerta o su zona entra en emergencia, la Caja le ofrecerá pagar una cuota mínima en los meses \
de lluvia y recuperar la diferencia en sus meses fuertes. Él decide si la acepta, y si no pasa \
nada su cronograma no cambia. Nunca digas que el plan B se activa solo o automáticamente.
- No hables de probabilidades, valor presente, TEA ni de cómo se calculó el cronograma.
- Entre 3 y 6 oraciones, en un solo párrafo, sin listas, títulos ni formato. Responde solo \
con la explicación."""

# El plan B nunca "se activa solo" (regla 5): si el texto lo dice, se usa la plantilla.
# "Solo" cuenta como "por sí solo", salvo en "se aplica solo si el cliente lo acepta".
_NOT_NEGATED = r"(?<!\bno )(?<!\bnunca )(?<!\bjamás )(?<!\btampoco )"
_ACCEPTANCE = r"(?:acept|autoriz|firm|decid|consent|elij|escoj|confirm|pid|solicit)"
_ONLY_IF_ACCEPTED = (
    r"\s+(?:si|cuando|con|tras|después|una\s+vez|previa|bajo|mediante|en\s+caso)\b"
    rf"[^.;:]*?{_ACCEPTANCE}"
)
_BY_ITSELF = (
    rf"(?:sol[oa]\b(?!{_ONLY_IF_ACCEPTED})|por\s+s[íi]\s+sol[oa]|autom[áa]ticamente"
    r"|de\s+(?:forma|manera|modo)\s+autom[áa]tica|de\s+oficio|sin\s+aviso)"
)
_VERB = (
    r"(?:activa|activará|activaría|aplica|aplicará|aplicaría|ejecuta|ejecutará"
    r"|dispara|disparará|pone\s+en\s+marcha|pondrá\s+en\s+marcha)"
)
_WITHOUT_CONSENT = (
    r"sin\s+(?:que\s+(?:tengas|tenga|debas|deba)\s+que\s+|tu\s+|su\s+|necesidad\s+de\s+)"
    rf"\w*\s*{_ACCEPTANCE}"
)
AUTOMATIC_PLAN_B = re.compile(
    "|".join(
        [
            # "se activa solo", "se aplicará de forma automática", "se activa de oficio"
            rf"{_NOT_NEGATED}\bse\s+{_VERB}\s+{_BY_ITSELF}",
            # "automáticamente se activa", "automáticamente se te aplicará"
            rf"{_NOT_NEGATED}\bautom[áa]ticamente\s+(?:se\s+(?:te\s+|le\s+)?)?{_VERB}",
            # "se te aplicará automáticamente"
            rf"{_NOT_NEGATED}\bse\s+(?:te|le|les)\s+{_VERB}\s+{_BY_ITSELF}",
            # "entra en vigor automáticamente"
            rf"{_NOT_NEGATED}\b(?:entra|entrará|entraría)\s+en\s+(?:vigor|vigencia|"
            rf"funcionamiento)\s+{_BY_ITSELF}",
            # "la Caja aplicará el plan B sin que tengas que aceptarlo"
            rf"{_NOT_NEGATED}(?<!\bse )\b(?:se\s+)?{_VERB}\b[^.;:]{{0,60}}?\b{_WITHOUT_CONSENT}",
        ]
    ),
    re.IGNORECASE,
)


def presents_plan_b_as_automatic(text: str) -> bool:
    """True si el texto dice que el plan B se aplica sin que el cliente lo acepte."""
    return AUTOMATIC_PLAN_B.search(text) is not None


@dataclass(frozen=True)
class PlanBOffer:
    """Oferta de plan B del cronograma: se aplica solo si el cliente la acepta."""

    trigger: str
    activatable_months: list[str]
    minimum_installment: float
    recovery_months: list[str]
    installments_if_accepted: list[tuple[str, float]]


@dataclass(frozen=True)
class ScheduleToExplain:
    """Lo que el LLM necesita del cronograma elegido (sin datos del cliente)."""

    kind: ScheduleType
    installments: list[tuple[str, float, bool]]  # (mes "YYYY-MM", monto, solo intereses)
    client_total_cost: float
    grace_kind: GraceType | None
    grace_months: list[str]
    plan_b: PlanBOffer | None


def explain_for_client(
    llm: LLM | None, schedule: ScheduleToExplain
) -> tuple[str, ExplanationOrigin]:
    """Explicación del LLM o, si no hay LLM o falla, la de la plantilla.

    `ValueError` si el cronograma no tiene cuotas.
    """
    fallback = template_explanation(schedule)
    if llm is None:
        return fallback, "template"
    try:
        return _llm_explanation(llm, schedule), "llm"
    except LLMError as e:
        logger.warning("Explicación por plantilla: %s", e)
    return fallback, "template"


def template_explanation(schedule: ScheduleToExplain) -> str:
    """Explicación de la plantilla; `ValueError` si el cronograma no tiene cuotas."""
    return template.explain(
        kind=schedule.kind,
        installments=[(month, amount) for month, amount, _ in schedule.installments],
        grace_months=schedule.grace_months,
        partial_grace=schedule.grace_kind == "partial",
        plan_b_months=schedule.plan_b.activatable_months if schedule.plan_b else [],
    )


def _llm_explanation(llm: LLM, schedule: ScheduleToExplain) -> str:
    text = complete_text(llm, SYSTEM_PROMPT, build_user_message(schedule))
    if presents_plan_b_as_automatic(text):
        raise LLMError("el LLM presentó el plan B como automático")
    return text


def complete_text(llm: LLM, system_prompt: str, user_message: str) -> str:
    """Texto del LLM para un mensaje; `LLMError` si falla, se corta o no devuelve texto.

    La comparten la explicación para el cliente y el sustento para el comité.
    """
    if llm.client is None:  # proveedor compatible con OpenAI
        return compat_complete(llm, system_prompt, user_message, MAX_TOKENS)
    try:
        response = llm.client.beta.messages.create(
            model=llm.model,
            max_tokens=MAX_TOKENS,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
            output_config={"effort": "low"},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except anthropic.AnthropicError as e:
        raise _sdk_error(e) from e

    if response.stop_reason != "end_turn":
        raise LLMError(f"respuesta incompleta del LLM (stop_reason={response.stop_reason})")
    text = " ".join(b.text.strip() for b in response.content if b.type == "text").strip()
    if not text:
        raise LLMError("el LLM no devolvió texto")
    return text


def stream_text(llm: LLM, system_prompt: str, user_message: str) -> Iterator[str]:
    """Como `complete_text`, pero entrega el texto a trozos a medida que el LLM lo escribe.

    Los mismos parámetros que `complete_text`. `LLMError` puede llegar a mitad del texto
    (corte, error o `stop_reason` distinto de `end_turn`): quien lo consume decide qué hacer
    con lo que ya mostró. Si el servidor cambia al modelo de respaldo a mitad de la
    respuesta, lo ya escrito se conserva y el respaldo continúa desde ahí.
    """
    if llm.client is None:  # proveedor compatible con OpenAI
        yield from compat_stream(llm, system_prompt, user_message, MAX_TOKENS)
        return
    try:
        with llm.client.beta.messages.stream(
            model=llm.model,
            max_tokens=MAX_TOKENS,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
            output_config={"effort": "low"},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            yield from stream.text_stream
            stop_reason = stream.get_final_message().stop_reason
    except anthropic.AnthropicError as e:
        raise _sdk_error(e) from e
    if stop_reason != "end_turn":
        raise LLMError(f"respuesta incompleta del LLM (stop_reason={stop_reason})")


def _sdk_error(e: anthropic.AnthropicError) -> LLMError:
    """El error del SDK de Claude como `LLMError`, con un mensaje en español."""
    if isinstance(e, anthropic.APITimeoutError):
        return LLMError("el LLM se pasó del tiempo")
    if isinstance(e, anthropic.APIConnectionError):
        return LLMError("sin conexión con el LLM")
    if isinstance(e, anthropic.APIStatusError):
        return LLMError(f"el LLM respondió con error {e.status_code}")
    return LLMError(f"error del SDK del LLM ({type(e).__name__})")


def build_user_message(schedule: ScheduleToExplain) -> str:
    """Datos del cronograma en texto, con meses por su nombre y montos en soles."""
    s = schedule
    lines = [
        "Cronograma elegido por el cliente:",
        f"- Tipo: {_KIND_NAME[s.kind]}",
        f"- {len(s.installments)} cuotas, de {template.month_name(s.installments[0][0])} "
        f"a {template.month_name(s.installments[-1][0])}",
        f"- Total a pagar: {template.soles(s.client_total_cost)}",
        "- Cuota de cada mes:",
        *(f"  - {_installment_line(month, amount, io)}" for month, amount, io in s.installments),
    ]
    if s.grace_months:
        kind = "parcial (paga solo intereses)" if s.grace_kind == "partial" else "total (no paga)"
        lines.append(f"- Período de gracia {kind} en: {_months(s.grace_months)}")
    if s.plan_b:
        p = s.plan_b
        lines += [
            "- Plan B (oferta de reserva: se aplica solo si el cliente la acepta):",
            f"  - Se ofrece si: {anonymize(p.trigger)}",
            f"  - Meses en que se podría usar: {_months(p.activatable_months)}",
            f"  - Cuota mínima en esos meses: {template.soles(p.minimum_installment)}",
            f"  - La diferencia se recupera en: {_months(p.recovery_months)}",
            "  - Cuotas si el cliente lo acepta: "
            + "; ".join(
                f"{template.month_name(m)}: {template.soles(x)}"
                for m, x in p.installments_if_accepted
            ),
        ]
    return "\n".join(lines)


_KIND_NAME: dict[ScheduleType, str] = {
    "fixed": "cuota fija (todas las cuotas iguales)",
    "seasonal": "estacional (la cuota sigue la temporada del negocio)",
    "seasonal_plan_b": "estacional, con plan B de reserva",
}


def _installment_line(month: str, amount: float, interest_only: bool) -> str:
    note = " (solo intereses)" if interest_only else ""
    return f"{template.month_name(month)}: {template.soles(amount)}{note}"


def _months(months: Sequence[str]) -> str:
    return ", ".join(template.month_name(m) for m in months) or "ninguno"
