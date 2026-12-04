"""Esquemas del perfil del cliente (salida del agente LLM o del formulario manual)."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.domain.contract import ClientProfile
from app.schemas.common import (
    MAX_ANNUAL_RATE,
    MAX_LOAN_AMOUNT,
    MAX_TERM_MONTHS,
    UNIQUE_ITEMS,
    CatalogId,
    InputModel,
    Integer,
    MonthlySoles,
    MonthOfYear,
    OutputModel,
    RequestMonth,
)
from app.schemas.credit_bureau import CreditBureauModel

MIN_CONVERSATION_CHARS = 20
MAX_CONVERSATION_CHARS = 20_000  # tope de costo del LLM: unas 5 000 palabras
_MONTH_LISTS = ("strong_months", "weak_months", "no_income_months")
_STRONG_ONLY = "Un mes fuerte no puede ser flojo ni sin ingreso."
# Pares que se contradicen. Flojo y sin ingreso a la vez no: el motor lo toma como sin
# ingreso, y así viene en casos reales (p. ej. el de la demo agricultor_chocope).
_CONTRADICTORY = (("strong_months", "weak_months"), ("strong_months", "no_income_months"))


class ClientProfileModel(InputModel):
    strong_months: list[MonthOfYear] = Field(
        default_factory=list,
        max_length=12,
        json_schema_extra=UNIQUE_ITEMS,
        description="Meses en que el negocio vende más que en un mes típico. " + _STRONG_ONLY,
    )
    weak_months: list[MonthOfYear] = Field(
        default_factory=list,
        max_length=12,
        json_schema_extra=UNIQUE_ITEMS,
        description="Meses en que el negocio vende menos que en un mes típico. No pueden "
        "ser fuertes",
    )
    no_income_months: list[MonthOfYear] = Field(
        default_factory=list,
        max_length=11,
        json_schema_extra=UNIQUE_ITEMS,
        description="Ciclo productivo sin ingreso del negocio (p. ej. de la siembra a la "
        "cosecha); al menos un mes del año debe tener ingreso. No pueden ser fuertes; si "
        "también están en weak_months, cuentan como sin ingreso",
    )
    typical_monthly_income: MonthlySoles = Field(
        gt=0, description="Ventas o ingresos del negocio en un mes típico"
    )
    evaluation_month: MonthOfYear | None = Field(
        default=None,
        description="Mes del año al que corresponde typical_monthly_income (el que evaluó el "
        "asesor). Sin él, el ingreso se toma como el promedio de los meses con ingreso. "
        "No puede ser un mes de no_income_months",
    )
    fixed_expenses: MonthlySoles = Field(
        description="Gastos mensuales del negocio y del hogar, sin las cuotas de créditos"
    )
    other_household_income: MonthlySoles = Field(
        default=0.0, description="Ingresos del hogar fuera del negocio (p. ej. del cónyuge)"
    )
    other_debt_payments: MonthlySoles = Field(
        default=0.0,
        description="Cuotas mensuales de créditos en otras entidades: se restan del saldo neto",
    )

    @model_validator(mode="after")
    def _consistent_months(self) -> Self:
        lists: dict[str, list[int]] = {name: getattr(self, name) for name in _MONTH_LISTS}
        for name, months in lists.items():
            if len(set(months)) != len(months):
                raise ValueError(f"{name} tiene meses repetidos")
        for a, b in _CONTRADICTORY:
            both = sorted(set(lists[a]) & set(lists[b]))
            if both:
                raise ValueError(f"{_STRONG_ONLY} Meses en {a} y en {b}: {both}")
        if self.evaluation_month is not None and self.evaluation_month in lists["no_income_months"]:
            raise ValueError(
                f"evaluation_month ({self.evaluation_month}) es un mes sin ingreso: el ingreso "
                "evaluado tiene que ser de un mes con ingreso"
            )
        return self

    def to_domain(self) -> ClientProfile:
        return ClientProfile(
            strong_months=sorted(self.strong_months),
            weak_months=sorted(self.weak_months),
            no_income_months=sorted(self.no_income_months),
            typical_monthly_income=self.typical_monthly_income,
            evaluation_month=self.evaluation_month,
            fixed_expenses=self.fixed_expenses,
            other_household_income=self.other_household_income,
            other_debt_payments=self.other_debt_payments,
        )


class ProfileRequest(InputModel):
    conversation: str = Field(
        min_length=MIN_CONVERSATION_CHARS,
        max_length=MAX_CONVERSATION_CHARS,
        # Al menos 20 caracteres que no sean espacios: solo espacios o saltos de línea no le
        # dan nada que leer al LLM y la llamada se pierde. Clases explícitas y no `\s`: cada
        # dialecto de regex (Rust en Pydantic, ECMA en el frontend) entiende `\s` distinto.
        pattern=rf"(?:[ \t\n\r]*[^ \t\n\r]){{{MIN_CONVERSATION_CHARS}}}",
        description="Conversación del asesor con el cliente, sin nombres ni documentos "
        f"(de {MIN_CONVERSATION_CHARS} a {MAX_CONVERSATION_CHARS:,} caracteres, al menos "
        f"{MIN_CONVERSATION_CHARS} que no sean espacios)",
    )
    business_type: CatalogId | None = Field(
        default=None, description="Ayuda al agente si ya se conoce"
    )


class RequestedLoanModel(OutputModel):
    """El préstamo que el cliente dijo que quiere pedir (no lo propone el asistente).

    Mismos límites que `ScheduleRequest`; cada campo es null si el cliente no lo dijo o si
    quedó fuera de rango.
    """

    amount: float | None = Field(
        default=None, gt=0, le=MAX_LOAN_AMOUNT, description="Monto que pidió, en soles"
    )
    term_months: Integer | None = Field(
        default=None, ge=1, le=MAX_TERM_MONTHS, description="Plazo que pidió, en meses"
    )
    annual_rate: float | None = Field(
        default=None,
        gt=0,
        lt=MAX_ANNUAL_RATE,
        description="TEA que mencionó, en decimales (0.32 = 32 %)",
    )
    first_payment_month: RequestMonth | None = Field(
        default=None, description="Mes de la primera cuota, si lo dijo (YYYY-MM)"
    )


class ProfileResponse(OutputModel):
    profile: ClientProfileModel
    origin: Literal["llm", "demo"]
    notices: list[str] = Field(
        description="El primero es el aviso general; los siguientes, las notas del asistente "
        "para el asesor (datos que faltan, supuestos, campos descartados)"
    )
    loan_request: RequestedLoanModel | None = Field(
        default=None,
        description="Monto, plazo, TEA y primera cuota que pidió el cliente, si los dijo. El "
        "asistente solo los copia: nunca los decide ni los sugiere. null si no dijo nada",
    )
    credit_bureau: CreditBureauModel | None = Field(
        default=None,
        description="Lo que el cliente declaró sobre sus deudas, como calificación sugerida. "
        "No es la central de riesgos: el asesor debe confirmarlo. null si no dijo nada",
    )
    business_type: CatalogId | None = Field(
        default=None,
        description="Giro del catálogo que corresponde a lo que describe la conversación. "
        "Si es distinto del enviado, va una nota en notices: el frontend debe avisar al "
        "cambiarlo. null si no se pudo identificar",
    )
