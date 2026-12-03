"""Esquemas del perfil del cliente (salida del agente LLM o del formulario manual)."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.domain.contract import ClientProfile
from app.schemas.common import InputModel, MonthOfYear, OutputModel, Soles


class ClientProfileModel(InputModel):
    strong_months: list[MonthOfYear] = Field(
        default_factory=list, description="Meses en que el negocio vende más que en un mes típico"
    )
    weak_months: list[MonthOfYear] = Field(
        default_factory=list, description="Meses en que el negocio vende menos que en un mes típico"
    )
    no_income_months: list[MonthOfYear] = Field(
        default_factory=list,
        description="Ciclo productivo sin ingreso del negocio (p. ej. de la siembra a la cosecha)",
    )
    typical_monthly_income: Soles = Field(
        gt=0, description="Ventas o ingresos del negocio en un mes típico"
    )
    fixed_expenses: Soles = Field(
        description="Gastos mensuales del negocio y del hogar, sin las cuotas de créditos"
    )
    other_household_income: Soles = Field(
        default=0.0, description="Ingresos del hogar fuera del negocio (p. ej. del cónyuge)"
    )
    other_debt_payments: Soles = Field(
        default=0.0,
        description="Cuotas mensuales de créditos en otras entidades: se restan del saldo neto",
    )

    @model_validator(mode="after")
    def _consistent_months(self) -> Self:
        for name in ("strong_months", "weak_months", "no_income_months"):
            months: list[int] = getattr(self, name)
            if len(set(months)) != len(months):
                raise ValueError(f"{name} tiene meses repetidos")
        if set(self.strong_months) & set(self.weak_months):
            raise ValueError("Un mes no puede ser fuerte y flojo a la vez")
        return self

    def to_domain(self) -> ClientProfile:
        return ClientProfile(
            strong_months=sorted(self.strong_months),
            weak_months=sorted(self.weak_months),
            no_income_months=sorted(self.no_income_months),
            typical_monthly_income=self.typical_monthly_income,
            fixed_expenses=self.fixed_expenses,
            other_household_income=self.other_household_income,
            other_debt_payments=self.other_debt_payments,
        )


class ProfileRequest(InputModel):
    conversation: str = Field(
        min_length=20,
        max_length=20_000,
        description="Conversación del asesor con el cliente, sin nombres ni documentos",
    )
    business_type: str | None = Field(default=None, description="Ayuda al agente si ya se conoce")


class ProfileResponse(OutputModel):
    profile: ClientProfileModel
    origin: Literal["llm", "demo"]
    notices: list[str]
