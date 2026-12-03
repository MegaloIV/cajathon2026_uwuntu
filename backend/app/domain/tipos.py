"""Contrato entre el motor de cálculo (domain/) y la API.

Archivo compartido: cualquier cambio lo aprueban Jeffry y Matías por PR
(docs/backend/README.md, sección 2). Son dataclasses sin FastAPI ni Pydantic
para que el motor se pruebe solo y se pueda usar desde un notebook.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal

import numpy as np

Escenario = Literal["normal", "lluvias_fuertes", "nino_fuerte", "nino_extraordinario"]
EstadoEnfen = Literal["no_activo", "vigilancia", "alerta"]
TipoCronograma = Literal["fijo", "estacional", "estacional_plan_b"]
TipoGracia = Literal["total", "parcial"]  # total: no paga; parcial: solo intereses
NivelAlerta = Literal["baja", "media", "alta"]

ESCENARIOS: tuple[Escenario, ...] = (
    "normal",
    "lluvias_fuertes",
    "nino_fuerte",
    "nino_extraordinario",
)


@dataclass(frozen=True)
class PerfilCliente:
    """Salida del agente LLM o del formulario manual."""

    meses_fuertes: list[int]  # 1..12
    meses_flojos: list[int]
    # ciclo productivo (p. ej. siembra → cosecha); [] si no aplica
    meses_sin_ingreso: list[int]
    ingreso_mensual_tipico: float
    gastos_fijos: float
    # capacidad de pago del hogar (p. ej. negocio del cónyuge)
    otros_ingresos_hogar: float = 0.0


@dataclass(frozen=True)
class Solicitud:
    """Lo que ingresa el analista."""

    giro: str
    zona: str
    monto: float
    plazo_meses: int
    tea: float
    mes_inicio: date
    perfil: PerfilCliente


@dataclass(frozen=True)
class ContextoDatos:
    """Lo arma la API al arrancar; el motor solo lo lee."""

    # giro -> 12 factores mensuales (promedio 1.0)
    estacionalidad: dict[str, np.ndarray]
    exposicion_zona: dict[str, float]  # zona -> 0..1 (peligro de inundación/huaico)
    rubro_proveedor: dict[str, str]  # giro -> giro proveedor (contagio)
    # escenario -> giro -> caída proporcional del ingreso
    golpe: dict[str, dict[str, float]]
    # zona -> 12 probabilidades de impacto por mes
    riesgo_zona_mes: dict[str, np.ndarray]
    prob_base: dict[str, float]  # escenario -> probabilidad base (ICEN)
    # estado ENFEN -> escenario -> multiplicador
    ajuste_enfen: dict[str, dict[str, float]]


@dataclass(frozen=True)
class Parametros:
    """De .env: EPSILON_ATRASO, ALFA_EXCEDENTE, BETA_CAPACIDAD, UMBRAL_ALERTA_ZONA,
    TOPE_COSTO_TOTAL, SEED."""

    epsilon_atraso: float
    alfa_excedente: float
    beta_capacidad: float  # cuota mínima como % del excedente en meses con ingreso
    umbral_alerta_zona: float  # desde aquí la zona activa plan B y alerta temprana
    tope_costo_total: float
    seed: int
    n_trayectorias: int = 1000


@dataclass(frozen=True)
class PeriodoGracia:
    tipo: TipoGracia
    meses: list[str]  # "YYYY-MM"


@dataclass(frozen=True)
class PlanB:
    """De reserva: no cambia el cronograma hasta que haya disparador."""

    disparador: str
    zona: str
    meses_activables: list[str]  # temporada de lluvias dentro del plazo
    cuota_minima: float
    meses_recuperacion: list[str]  # "YYYY-MM"


@dataclass(frozen=True)
class AlertaTemprana:
    """Recomendación al asesor; nunca niega el crédito."""

    nivel: NivelAlerta
    meses_riesgo: list[str]
    plazo_max_recomendado: int  # para terminar de pagar antes de la temporada de riesgo
    recomendacion: str


@dataclass(frozen=True)
class Cronograma:
    tipo: TipoCronograma
    cuotas: list[tuple[str, float, bool]]  # ("YYYY-MM", monto, solo_intereses)
    periodo_gracia: PeriodoGracia | None
    vp_caja: float
    costo_total_cliente: float
    p_atraso: dict[str, float]  # escenario -> probabilidad
    p_atraso_ponderada: float
    plan_b: PlanB | None


@dataclass(frozen=True)
class Resultado:
    escenarios: dict[str, float]
    estado_enfen: EstadoEnfen
    alerta_temprana: AlertaTemprana | None
    cronogramas: list[Cronograma]  # siempre 3: fijo, estacional, estacional_plan_b
    avisos: list[str]  # p. ej. "se relajó ε a 0.15 porque no había solución"


@dataclass(frozen=True)
class PlanZonaMes:
    """Una fila de la vista de planificación regional."""

    zona: str
    mes: str  # "YYYY-MM"
    riesgo: float  # probabilidad de impacto climático
    cartera_expuesta: float  # saldo de la cartera en la zona y rubros expuestos
    factor_meta_colocacion: float  # 1.0 = meta normal; 0.2 = bajar la meta al 20 %
    peso_cobranza: float  # 0..1: cuánto del esfuerzo del asesor va a cobranza
