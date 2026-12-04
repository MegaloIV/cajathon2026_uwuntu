"""Configuración de la API: único módulo que lee variables de entorno.

Los valores vienen del `.env` de la raíz del repositorio (generado desde `.env.equipo`
con dotenvx, ver docs/entorno.md) o de las variables del proceso (Docker, VPS). Todo
tiene un valor por defecto para que la API y los tests funcionen sin `.env`.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]
_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")  # supabase start en local usa http


@dataclass(frozen=True)
class BusinessPolicy:
    """Umbrales de negocio ya validados (supuestos a confirmar con la Caja)."""

    amber_p_late: float
    red_p_late: float
    campaign_floor: float
    very_high_risk: float
    campaign_min_share: float
    visit_pressure: float
    visit_shortfall: float


class Settings(BaseSettings):
    """Variables de entorno del backend (los nombres van en mayúsculas en el `.env`)."""

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",  # el .env también trae variables del frontend y de Docker
    )

    # Supabase
    database_url: SecretStr | None = None
    db_pool_min: int = Field(default=1, ge=0, le=50)
    db_pool_max: int = Field(default=5, ge=1, le=50)
    supabase_url: str | None = None
    supabase_secret_key: SecretStr | None = None
    # Verificar el token de Supabase Auth en cada petición. Solo se apaga en local y en
    # los tests (AUTH_REQUIRED=false): en el VPS va siempre en true.
    auth_required: bool = True

    # LLM. Dos proveedores: la API de Claude (SDK `anthropic`) o una compatible con OpenAI
    # Chat Completions (p. ej. Devlum, https://devlum.ai/apidocs). Con "auto" decide la clave:
    # `sk-ant-…` es Claude; `sk-dl-…` o un `LLM_BASE_URL` definido es la compatible con OpenAI.
    llm_api_key: SecretStr | None = None
    llm_model: str = Field(default="claude-haiku-5-5", min_length=1)
    llm_provider: Literal["auto", "anthropic", "openai"] = "auto"
    llm_base_url: str | None = None  # solo para "openai"; por defecto la de Devlum
    # Segundos por llamada. El sustento para el comité tarda ~25 s con Devlum.
    llm_timeout_seconds: float = Field(default=45.0, gt=0, le=240)

    # API
    frontend_origin: str = "http://localhost:5173"
    data_dir: Path = Path("./data")
    offline_mode: bool = False
    # Cartera (vista de gerencia): procesos para evaluar los 600 clientes en paralelo (0 = uno
    # solo) y si se precalcula en segundo plano al arrancar y al cambiar el ENFEN. Los
    # resultados son idénticos con cualquier valor.
    portfolio_workers: int = Field(default=0, ge=0, le=16)
    portfolio_precompute: bool = False
    seed: int = Field(default=2026, ge=0)
    # Trayectorias de Monte Carlo por evaluación: con 4000 el ruido de P(atraso) baja de ~±0.9 a
    # ~±0.2 puntos y cada evaluación sigue por debajo de 0.1 s. La cartera usa 200 por cliente.
    simulation_paths: int = Field(
        default=4000, ge=100, le=20000
    )  # np.random.default_rng no acepta negativas

    # Parámetros de la Caja (supuestos hasta que los defina). Rangos: fracciones con sentido;
    # un valor fuera de rango detiene el arranque con un mensaje claro en vez de dar
    # cronogramas absurdos.
    late_epsilon: float = Field(default=0.10, gt=0.0, lt=1.0)
    surplus_alpha: float = Field(default=0.40, gt=0.0, le=1.0)
    capacity_beta: float = Field(default=0.30, ge=0.0, le=1.0)
    zone_alert_threshold: float = Field(default=0.30, gt=0.0, le=1.0)
    total_cost_cap: float = Field(default=0.05, ge=0.0, le=1.0)

    # Umbrales de negocio: supuestos del equipo, SIN validar con la Caja. Todos en un solo
    # lugar y ajustables por variable de entorno (POLICY_*) sin tocar código; qué es cada uno,
    # por qué se eligió y qué preguntarle a la Caja: docs/supuestos-a-validar.md. Los valores
    # por defecto son los mismos que las constantes de domain/ (lo comprueba un test).
    # Semáforo del asesor por probabilidad de atraso del cronograma recomendado.
    policy_amber_p_late: float = Field(default=0.15, gt=0.0, lt=1.0)
    policy_red_p_late: float = Field(default=0.40, gt=0.0, lt=1.0)
    # Planificación: piso de la meta en campaña, riesgo que lo anula y peso mínimo de los
    # giros de campaña para que la campaña aplique a la zona.
    policy_campaign_floor: float = Field(default=0.8, gt=0.0, le=1.0)
    policy_very_high_risk: float = Field(default=0.7, gt=0.0, le=1.0)
    policy_campaign_min_share: float = Field(default=0.25, gt=0.0, le=1.0)
    # Cobranza: desde aquí se sugiere visitar (cuota / excedente y P(no alcanza)).
    policy_visit_pressure: float = Field(default=0.8, gt=0.0, le=1.0)
    policy_visit_shortfall: float = Field(default=0.2, gt=0.0, le=1.0)

    @field_validator("supabase_url", mode="before")
    @classmethod
    def _supabase_url(cls, value: object) -> object:
        """URL https del proyecto (http solo en local); vacía cuenta como sin configurar."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if not isinstance(value, str):
            return value
        url = value.strip().rstrip("/")
        parts = urlsplit(url)
        local = parts.hostname in _LOCAL_HOSTS
        if parts.scheme not in ("https", "http") or not parts.hostname:
            raise ValueError("SUPABASE_URL debe ser una URL https, p. ej. https://<id>.supabase.co")
        if parts.scheme == "http" and not local:
            raise ValueError("SUPABASE_URL debe usar https (http solo con localhost)")
        if parts.query or parts.fragment or parts.username or parts.password:
            raise ValueError("SUPABASE_URL no lleva usuario, parámetros ni fragmento")
        return url

    @field_validator("frontend_origin", mode="before")
    @classmethod
    def _frontend_origin(cls, value: object) -> object:
        """Orígenes exactos del frontend para CORS, separados por coma.

        Cada uno es esquema, dominio y puerto, sin ruta. Se aceptan varios para servir el
        mismo frontend desde más de un dominio (p. ej. Cloud Run y Cloudflare Pages).
        """
        if not isinstance(value, str):
            return value
        origins: list[str] = []
        for item in value.split(","):
            origin = item.strip().rstrip("/")  # con "/" al final, CORS nunca coincidiría
            parts = urlsplit(origin)
            if parts.scheme not in ("https", "http") or not parts.hostname:
                raise ValueError(
                    "FRONTEND_ORIGIN debe ser uno o más orígenes http(s) separados por coma, "
                    "p. ej. http://localhost:5173 (tampoco se acepta '*')"
                )
            if parts.path or parts.query or parts.fragment or parts.username or parts.password:
                raise ValueError("FRONTEND_ORIGIN es solo esquema, dominio y puerto, sin ruta")
            try:
                parts.port  # noqa: B018  # valida el puerto (lanza ValueError si no es un número)
            except ValueError as e:
                raise ValueError("FRONTEND_ORIGIN tiene un puerto inválido") from e
            if origin not in origins:
                origins.append(origin)
        return ",".join(origins)

    @property
    def frontend_origins(self) -> list[str]:
        """Lista de orígenes permitidos por CORS (`FRONTEND_ORIGIN` separado por coma)."""
        return self.frontend_origin.split(",")

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.db_pool_min > self.db_pool_max:
            raise ValueError("DB_POOL_MIN no puede ser mayor que DB_POOL_MAX")
        if self.capacity_beta > self.surplus_alpha:
            raise ValueError(
                "CAPACITY_BETA (cuota mínima) no puede ser mayor que SURPLUS_ALPHA (cuota máxima)"
            )
        if self.policy_red_p_late <= self.policy_amber_p_late:
            raise ValueError("POLICY_RED_P_LATE debe ser mayor que POLICY_AMBER_P_LATE")
        return self

    @property
    def policy(self) -> BusinessPolicy:
        """Los umbrales de negocio (POLICY_*) que la capa api/ inyecta al motor."""
        return BusinessPolicy(
            amber_p_late=self.policy_amber_p_late,
            red_p_late=self.policy_red_p_late,
            campaign_floor=self.policy_campaign_floor,
            very_high_risk=self.policy_very_high_risk,
            campaign_min_share=self.policy_campaign_min_share,
            visit_pressure=self.policy_visit_pressure,
            visit_shortfall=self.policy_visit_shortfall,
        )


@lru_cache
def get_settings() -> Settings:
    """Settings leídos una sola vez por proceso."""
    return Settings()
