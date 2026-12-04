from pydantic import SecretStr

from app.agent.llm import MAX_RETRIES, TIMEOUT_SECONDS, create_llm
from app.config import Settings


def _settings(**kwargs) -> Settings:
    return Settings(_env_file=None, database_url=None, **kwargs)  # pyright: ignore[reportCallIssue]


def test_no_client_without_api_key():
    assert create_llm(_settings(llm_api_key=None)) is None


def test_no_client_with_blank_api_key():
    assert create_llm(_settings(llm_api_key=SecretStr("  "))) is None


def test_no_client_in_offline_mode():
    assert create_llm(_settings(llm_api_key=SecretStr("clave-falsa"), offline_mode=True)) is None


def test_client_uses_configured_model_timeout_and_no_retries():
    llm = create_llm(_settings(llm_api_key=SecretStr("clave-falsa"), llm_model="otro-modelo"))
    assert llm is not None
    assert llm.client is not None
    try:
        assert llm.model == "otro-modelo"
        assert llm.client.timeout == TIMEOUT_SECONDS
        assert llm.client.max_retries == MAX_RETRIES == 0
    finally:
        llm.client.close()
