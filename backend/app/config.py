"""Configuración de la API: único módulo que lee variables de entorno.

Los valores vienen del `.env` de la raíz del repositorio (generado desde `.env.equipo`
con dotenvx, ver docs/entorno.md) o de las variables del proceso (Docker, VPS). Todo
tiene un valor por defecto para que la API y los tests funcionen sin `.env`.
"""

from functools import lru_cache
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]
_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")  # supabase start en local usa http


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

    # LLM
    llm_api_key: SecretStr | None = None
    llm_model: str = Field(default="claude-sonnet-5-5", min_length=1)

    # API
    frontend_origin: str = "http://localhost:5173"
    data_dir: Path = Path("./data")
    offline_mode: bool = False
    # Cartera (vista de gerencia): procesos para evaluar los 600 clientes en paralelo (0 = uno
    # solo) y si se precalcula en segundo plano al arrancar y al cambiar el ENFEN. Los
    # resultados son idénticos con cualquier valor.
    portfolio_workers: int = Field(default=0, ge=0, le=16)
    portfolio_precompute: bool = False
    seed: int = Field(default=2026, ge=0)  # np.random.default_rng no acepta negativas

    # Parámetros de la Caja (supuestos hasta que los defina). Rangos: fracciones con sentido;
    # un valor fuera de rango detiene el arranque con un mensaje claro en vez de dar
    # cronogramas absurdos.
    late_epsilon: float = Field(default=0.10, gt=0.0, lt=1.0)
    surplus_alpha: float = Field(default=0.40, gt=0.0, le=1.0)
    capacity_beta: float = Field(default=0.30, ge=0.0, le=1.0)
    zone_alert_threshold: float = Field(default=0.30, gt=0.0, le=1.0)
    total_cost_cap: float = Field(default=0.05, ge=0.0, le=1.0)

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
        return self


@lru_cache
def get_settings() -> Settings:
    """Settings leídos una sola vez por proceso."""
    return Settings()
