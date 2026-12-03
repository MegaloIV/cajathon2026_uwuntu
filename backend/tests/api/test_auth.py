"""Sesión de Supabase Auth: token, roles y evaluaciones de cada asesor."""

import base64
import json
import time
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.api.auth import DEFAULT_ROLE, Authenticator, pool_roles
from app.api.deps import get_evaluation_store
from app.db.profiles import Role
from app.main import create_app
from tests.api.conftest import offline_settings
from tests.api.test_evaluations import HIGH_RISK_ZONE, MemoryStore

SUPABASE_URL = "https://proyecto.supabase.co"
ISSUER = SUPABASE_URL + "/auth/v1"

ANALYST = uuid4()
OTHER_ANALYST = uuid4()
MANAGER = uuid4()
ROLES: dict[UUID, Role] = {
    ANALYST: "analista",
    OTHER_ANALYST: "analista",
    MANAGER: "gerente_regional",
}

_KEY = ec.generate_private_key(ec.SECP256R1())
_OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


def token(user: UUID, key: Any = _KEY, **overrides: object) -> str:
    """Token como los de Supabase Auth (ES256), firmado con la llave de prueba."""
    now = int(time.time())
    claims: dict[str, object] = {
        "sub": str(user),
        "aud": "authenticated",
        "iss": ISSUER,
        "role": "authenticated",
        "iat": now,
        "exp": now + 3600,
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="ES256", headers={"kid": "prueba"})


def bearer(user: UUID, **overrides: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(user, **overrides)}"}


def _authenticator(roles: dict[UUID, Role] | None = None) -> Authenticator:
    lookup = roles if roles is not None else ROLES
    return Authenticator(
        SUPABASE_URL, roles=lookup.get, signing_key=lambda _token: _KEY.public_key()
    )


def _settings(**changes: object):
    return offline_settings().model_copy(
        update={"auth_required": True, "supabase_url": SUPABASE_URL, **changes}
    )


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def client(store) -> Iterator[TestClient]:
    app = create_app(_settings())
    app.dependency_overrides[get_evaluation_store] = lambda: store
    with TestClient(app) as c:
        app.state.auth = _authenticator()  # sin red: la llave pública de prueba
        yield c


# ---------------------------------------------------------------------------------
# Token
# ---------------------------------------------------------------------------------


def test_health_and_docs_do_not_need_a_session(client):
    assert client.get("/health").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_api_without_token_returns_401(client):
    response = client.get("/api/v1/enfen/status")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_valid_token_is_accepted(client):
    assert client.get("/api/v1/enfen/status", headers=bearer(ANALYST)).status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 3600},  # vencido
        {"iss": "https://otro.supabase.co/auth/v1"},  # de otro proyecto
        {"aud": "anon"},  # no es una sesión de usuario
        {"sub": "no-es-un-uuid"},
    ],
)
def test_invalid_tokens_return_401(client, overrides):
    response = client.get("/api/v1/enfen/status", headers=bearer(ANALYST, **overrides))
    assert response.status_code == 401


def test_token_signed_with_another_key_returns_401(client):
    forged = token(ANALYST, key=_OTHER_KEY)
    response = client.get("/api/v1/enfen/status", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_unsigned_token_returns_401(client):
    def part(data: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    claims = {"sub": str(MANAGER), "aud": "authenticated", "iss": ISSUER, "exp": 2**31}
    unsigned = f"{part({'alg': 'none', 'typ': 'JWT'})}.{part(claims)}."
    response = client.get("/api/v1/enfen/status", headers={"Authorization": f"Bearer {unsigned}"})
    assert response.status_code == 401


def test_without_supabase_url_returns_503():
    with TestClient(create_app(_settings(supabase_url=None))) as client:
        response = client.get("/api/v1/enfen/status", headers=bearer(ANALYST))
    assert response.status_code == 503


def test_auth_disabled_needs_no_token():
    with TestClient(create_app(offline_settings())) as client:
        assert client.get("/api/v1/enfen/status").status_code == 200
        assert client.get("/api/v1/planning/zones").status_code == 200


# ---------------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/v1/planning/zones", None),
        ("POST", "/api/v1/portfolio/simulation", {}),
        ("PUT", "/api/v1/enfen/status", {"status": "watch"}),
    ],
)
def test_manager_views_reject_analysts(client, method, path, body):
    response = client.request(method, path, json=body, headers=bearer(ANALYST))
    assert response.status_code == 403
    assert "analista" in response.json()["detail"]


def test_managers_can_plan_and_change_enfen(client):
    headers = bearer(MANAGER)
    assert client.get("/api/v1/planning/zones", headers=headers).status_code == 200
    response = client.put("/api/v1/enfen/status", json={"status": "watch"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "watch"


def test_user_without_profile_is_an_analyst(client):
    stranger = uuid4()
    assert client.get("/api/v1/enfen/status", headers=bearer(stranger)).status_code == 200
    assert client.get("/api/v1/planning/zones", headers=bearer(stranger)).status_code == 403


def test_role_is_cached_but_missing_profiles_are_retried():
    calls: list[UUID] = []
    roles: dict[UUID, Role] = {}

    def lookup(user: UUID) -> Role | None:
        calls.append(user)
        return roles.get(user)

    auth = Authenticator(SUPABASE_URL, roles=lookup, signing_key=lambda _t: _KEY.public_key())
    assert auth.user(token(MANAGER)).role == DEFAULT_ROLE  # todavía sin perfil
    roles[MANAGER] = "gerente_negocios"
    assert auth.user(token(MANAGER)).role == "gerente_negocios"
    assert auth.user(token(MANAGER)).role == "gerente_negocios"
    assert len(calls) == 2  # la tercera sale de la caché


def test_pool_roles_without_database_is_none():
    assert pool_roles(None)(MANAGER) is None


# ---------------------------------------------------------------------------------
# Evaluaciones de cada asesor
# ---------------------------------------------------------------------------------


def _evaluate(client: TestClient, user: UUID, payload: dict[str, object]) -> str:
    response = client.post(
        "/api/v1/schedules", json={**payload, "zone": HIGH_RISK_ZONE}, headers=bearer(user)
    )
    assert response.status_code == 200
    return response.json()["evaluation_id"]


def test_evaluation_is_saved_with_its_advisor(client, store, valid_payload):
    evaluation_id = _evaluate(client, ANALYST, valid_payload)
    assert store.saved[UUID(evaluation_id)].advisor_id == ANALYST


def test_analyst_only_sees_own_evaluations(client, valid_payload):
    evaluation_id = _evaluate(client, ANALYST, valid_payload)
    path = f"/api/v1/evaluations/{evaluation_id}/plan-b"
    assert client.get(path, headers=bearer(ANALYST)).status_code == 200
    assert client.get(path, headers=bearer(OTHER_ANALYST)).status_code == 404
    other = client.post(path, json={"action": "offer"}, headers=bearer(OTHER_ANALYST))
    assert other.status_code == 404
    assert client.get(path, headers=bearer(MANAGER)).status_code == 200


def test_plan_b_history_records_who_changed_it(client, valid_payload):
    evaluation_id = _evaluate(client, ANALYST, valid_payload)
    path = f"/api/v1/evaluations/{evaluation_id}/plan-b"
    client.post(path, json={"action": "offer"}, headers=bearer(ANALYST))
    response = client.post(path, json={"action": "accept"}, headers=bearer(MANAGER))
    history = response.json()["history"]
    assert [h["changed_by"] for h in history] == [str(ANALYST), str(MANAGER)]
