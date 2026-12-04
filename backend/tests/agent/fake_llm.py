"""Cliente falso del SDK `anthropic` para los tests: nunca se llama a la API real."""

import json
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

    def sent_text(self) -> str:
        """Todo el texto enviado al LLM (prompt del sistema y mensajes)."""
        call = self.calls[-1]
        return call["system"] + "".join(m["content"] for m in call["messages"])


def fake_llm(**kwargs: Any) -> tuple[LLM, FakeMessages]:
    messages = FakeMessages(**kwargs)
    client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return LLM(client=cast(anthropic.Anthropic, client), model="claude-sonnet-5-5"), messages
