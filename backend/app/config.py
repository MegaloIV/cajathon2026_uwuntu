"""Configuración de la API: único módulo que lee variables de entorno.

Los valores vienen del `.env` de la raíz del repositorio (generado desde `.env.equipo`
con dotenvx, ver docs/entorno.md) o de las variables del proceso (Docker, VPS). Todo
tiene un valor por defecto para que la API y los tests funcionen sin `.env`.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Variables de entorno del backend (los nombres van en mayúsculas en el `.env`)."""

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",  # el .env también trae variables del frontend y de Docker
    )

    # Supabase
    database_url: SecretStr | None = None
    db_pool_min: int = 1
    db_pool_max: int = 5
    supabase_url: str | None = None
    supabase_secret_key: SecretStr | None = None
    # Verificar el token de Supabase Auth en cada petición. Solo se apaga en local y en
    # los tests (AUTH_REQUIRED=false): en el VPS va siempre en true.
    auth_required: bool = True

    # LLM
    llm_api_key: SecretStr | None = None
    llm_model: str = "claude-opus-5-5"

    # API
    frontend_origin: str = "http://localhost:5173"
    data_dir: Path = Path("./data")
    offline_mode: bool = False
    seed: int = 2026

    # Parámetros de la Caja (supuestos hasta que los defina)
    late_epsilon: float = 0.10
    surplus_alpha: float = 0.40
    capacity_beta: float = 0.30
    zone_alert_threshold: float = 0.30
    total_cost_cap: float = 0.05


@lru_cache
def get_settings() -> Settings:
    """Settings leídos una sola vez por proceso."""
    return Settings()
