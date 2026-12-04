"""Tipos y modelos base compartidos por todos los esquemas de la API."""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints
from pydantic.config import JsonDict

# Topes de lo que entra a la API: ningún microcrédito ni flujo mensual de un cliente se acerca.
# El motor no revisa que los números sean finitos ni razonables: el borde es la API.
MAX_MONTHLY_SOLES = 10_000_000.0
MAX_TERM_MONTHS = 60
MAX_LOAN_AMOUNT = 1_000_000.0  # monto máximo del préstamo, en soles
MAX_ANNUAL_RATE = 3.0  # TEA máxima (exclusiva), en decimales: 3 = 300 %
MAX_ID_LENGTH = 64
MAX_LIST_ZONES = 200

Month = Annotated[
    str,
    StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    Field(description="Mes en formato YYYY-MM", examples=["2027-01"]),
]
# Mes que llega en una solicitud: solo del 2000 al 2099. Un año 0000 rompe `date()` y uno
# como 9999 hace que el cronograma termine en un año de 5 cifras.
RequestMonth = Annotated[
    str,
    StringConstraints(pattern=r"^20\d{2}-(0[1-9]|1[0-2])$"),
    Field(description="Mes en formato YYYY-MM, del 2000-01 al 2099-12", examples=["2027-01"]),
]


def _integral_float_to_int(value: object) -> object:
    """JSON Schema cuenta `12.0` como entero; los modelos estrictos no. `true` sigue sin valer."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


# Entero para los modelos estrictos: acepta 12 y 12.0, rechaza 12.5, "12" y true.
Integer = Annotated[int, BeforeValidator(_integral_float_to_int)]
# Los límites van antes del validador: si no, el OpenAPI los muestra como `ge`/`le` sueltos.
MonthOfYear = Annotated[
    int,
    Field(ge=1, le=12, description="Mes del año: 1 = enero"),
    BeforeValidator(_integral_float_to_int),
]
# Las listas sin repetidos se validan en cada modelo (con un mensaje en español); esto solo
# lo declara en el OpenAPI.
UNIQUE_ITEMS: JsonDict = {"uniqueItems": True}
Probability = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
Soles = Annotated[float, Field(ge=0.0, allow_inf_nan=False, description="Monto en soles")]
MonthlySoles = Annotated[
    float,
    Field(
        ge=0.0,
        le=MAX_MONTHLY_SOLES,
        allow_inf_nan=False,
        description="Monto mensual en soles (hasta 10 millones)",
    ),
]
# Ids de los catálogos (`/catalogs`): minúsculas, dígitos y guion bajo, como `el_porvenir`.
CatalogId = Annotated[
    str,
    StringConstraints(pattern=r"^[a-z0-9_]+$", min_length=1, max_length=MAX_ID_LENGTH),
    Field(description="Id de `/catalogs`: minúsculas, dígitos y _ (hasta 64 caracteres)"),
]


class InputModel(BaseModel):
    """Base de lo que recibe la API.

    - Rechaza campos desconocidos (avisa de errores de tipeo).
    - Rechaza los `NaN` e `Infinity` que el JSON de Python acepta: ningún número que entra
      al motor puede ser no finito.
    - Estricta con los tipos: `false` no vale como 0, ni `"12"` como 12, ni `12.5` como plazo.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


class OutputModel(BaseModel):
    """Base de lo que devuelve la API."""


class EchoedOutputModel(OutputModel):
    """Salida que el frontend puede devolver tal cual en otra petición.

    Es el caso del cronograma en `POST /schedules/explanation`: estricta con los tipos y sin
    `NaN` ni `Infinity`, como una entrada.
    """

    model_config = ConfigDict(allow_inf_nan=False, strict=True)


class ErrorResponse(OutputModel):
    """Error con un mensaje en español (401, 403, 404, 409, 413, 503 y los 422 del motor)."""

    detail: str = Field(description="Qué pasó, en español, listo para mostrar")


class ValidationErrorItem(OutputModel):
    """Un error de validación de FastAPI: dónde está y qué falla."""

    loc: list[str | int]
    msg: str
    type: str


class UnprocessableResponse(OutputModel):
    """422: el cuerpo no pasa la validación (lista) o el motor lo rechaza (texto en español)."""

    detail: str | list[ValidationErrorItem] = Field(
        description="Lista de errores de validación del cuerpo o de los parámetros, o el "
        "mensaje del motor en español (p. ej. giro o zona fuera del catálogo)"
    )


def round_amount(amount: float) -> float:
    """Los montos se redondean a 2 decimales solo al responder."""
    return round(amount, 2)
