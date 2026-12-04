"""Cliente falso del SDK `anthropic` para los tests: nunca se llama a la API real."""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import httpx2

from app.agent.llm import LLM

_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")

VALID_PROFILE = {
    "profile": {
        "strong_months": [7, 8, 9],
        "weak_months": [3, 4],
        "no_income_months": [1, 2],
        "typical_monthly_income": 5000,
        "fixed_expenses": 3000,
        "other_household_income": 900,
        "other_debt_payments": 300,
    },
    "advisor_notes": ["Confirmar con el cuaderno las ventas de agosto."],
}

# Apuntes rápidos de un asesor (caso real del equipo) y lo que el LLM debería devolver.
NOTES_CONVERSATION = (
    "steven gana 4000 soles al mes. está pagando 300 mensual en bcp. tiene ingresos externos "
    "que ascienden a 500 soles x mes por parte de su esposa. no es moroso en sus deudas. vende "
    "mas a fines de año, noviembre a enero y en julio. quiere pedir un prestamo con una tea de "
    "32% a un año por un monto de 6k soles para abrir otra panaderia"
)
NOTES_EXTRACTION = {
    "profile": {
        "strong_months": [11, 12, 1, 7],
        "weak_months": [],
        "no_income_months": [],
        "typical_monthly_income": 4000,
        "evaluation_month": None,
        "fixed_expenses": 0,
        "other_household_income": 500,
        "other_debt_payments": 300,
    },
    "advisor_notes": [
        "No mencionó gastos del negocio ni del hogar: se puso 0; pregúntalos antes de evaluar.",
        "Confirma si los 4000 son lo que vende o lo que le queda.",
    ],
    "loan_request": {
        "amount": 6000,
        "term_months": 12,
        "annual_rate": 0.32,
        "first_payment_month": None,
    },
    "credit_bureau": {"sbs_rating": "normal", "has_overdue_debts": False},
    "business_type": "bakery",
}


def timeout_error() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=_REQUEST)


def server_error() -> anthropic.InternalServerError:
    response = httpx2.Response(500, request=_REQUEST)
    return anthropic.InternalServerError("error", response=response, body=None)


@dataclass
class FakeMessages:
    """Imita `client.beta.messages`: guarda cada llamada y responde lo configurado.

    `parse` valida el JSON con `output_format`, como el SDK: si no cumple el esquema,
    lanza `pydantic.ValidationError`.
    """

    output_json: str = json.dumps(VALID_PROFILE)
    text: str = "Pagarás 12 cuotas."
    stop_reason: str = "end_turn"
    error: Exception | None = None
    stream_error: Exception | None = None  # se lanza a mitad del texto, tras el primer trozo
    calls: list[dict[str, Any]] = field(default_factory=list)

    def parse(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        parsed = kwargs["output_format"].model_validate_json(self.output_json)
        return SimpleNamespace(parsed_output=parsed, stop_reason=self.stop_reason, content=[])

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        content = [
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=self.text),
        ]
        return SimpleNamespace(stop_reason=self.stop_reason, content=content)

    def stream(self, **kwargs: Any) -> "FakeStream":
        """Imita `client.beta.messages.stream`: entrega `text` en trozos de una palabra."""
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        words = self.text.split(" ")
        chunks = [w + " " for w in words[:-1]] + [words[-1]]
        return FakeStream(chunks, self.stop_reason, self.stream_error)

    def sent_text(self) -> str:
        """Todo el texto enviado al LLM (prompt del sistema y mensajes)."""
        call = self.calls[-1]
        return call["system"] + "".join(m["content"] for m in call["messages"])


class FakeStream:
    """Imita el `BetaMessageStream` del SDK: `text_stream` y `get_final_message()`."""

    def __init__(self, chunks: list[str], stop_reason: str, error: Exception | None) -> None:
        self._chunks = chunks
        self._stop_reason = stop_reason
        self._error = error
        self.closed = False
        self.text_stream = self._text()

    def __enter__(self) -> "FakeStream":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.closed = True

    def _text(self) -> Iterator[str]:
        for i, chunk in enumerate(self._chunks):
            if i == 1 and self._error is not None:
                raise self._error
            yield chunk

    def get_final_message(self) -> SimpleNamespace:
        return SimpleNamespace(stop_reason=self._stop_reason)


def fake_llm(**kwargs: Any) -> tuple[LLM, FakeMessages]:
    messages = FakeMessages(**kwargs)
    client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return LLM(client=cast(anthropic.Anthropic, client), model="claude-sonnet-5-5"), messages
