"""Tokens de sesión maliciosos o mal formados: nunca dan 500 ni abren una sesión."""

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from app.api.auth import (
    DEFAULT_ROLE,
    MAX_TOKEN_LENGTH,
    Authenticator,
    AuthUnavailableError,
    InvalidSessionError,
)
from app.db.profiles import Role
from app.main import create_app
from tests.api.test_auth import _KEY, ANALYST, ISSUER, MANAGER, SUPABASE_URL, _settings, token

PATH = "/api/v1/enfen/status"
NOW = int(time.time())

_RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_PEM = _KEY.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _claims(**overrides: object) -> dict[str, object]:
    claims: dict[str, object] = {
        "sub": str(MANAGER),
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": NOW,
        "exp": NOW + 3600,
    }
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not _DROP}


_DROP = object()  # marca para quitar un claim


def hs256_with_public_key(claims: dict[str, object], kid: str = "prueba") -> str:
    """Confusión de algoritmo: HS256 firmado con la llave PÚBLICA como secreto."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": kid}).encode())
    payload = _b64(json.dumps(claims).encode())
    signature = hmac.new(_PUBLIC_PEM, f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(signature)}"


def _authenticator(roles: dict[UUID, Any] | None = None) -> Authenticator:
    lookup: dict[UUID, Any] = roles if roles is not None else {MANAGER: "gerente_regional"}
    return Authenticator(
        SUPABASE_URL, roles=lambda u: lookup.get(u), signing_key=lambda _t: _KEY.public_key()
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(_settings())
    with TestClient(app) as c:
        app.state.auth = _authenticator()
        yield c


# ---------------------------------------------------------------------------------
# Header Authorization
# ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "header",
    [
        "",
        "Bearer",
        "Bearer ",
        "Bearer    ",
        "Basic dXN1YXJpbzpjbGF2ZQ==",
        "Token abc.def.ghi",
        "Bearerabc.def.ghi",
        "Bearer abc.def.ghi",
        "Bearer a.b",
        "Bearer ...",
        "Bearer " + "a" * (MAX_TOKEN_LENGTH + 1),
        "Bearer " + ".".join(["a" * 5000] * 3),
        "Bearer null",
        "Bearer undefined",
        "Bearer {}",
    ],
)
def test_malformed_authorization_header_returns_401(client, header):
    response = client.get(PATH, headers={"Authorization": header})
    assert response.status_code == 401


@pytest.mark.parametrize("spaces", ["  ", "\t", "   "])
def test_valid_token_with_extra_spaces_never_gives_500(client, spaces):
    response = client.get(PATH, headers={"Authorization": f"Bearer{spaces}{token(MANAGER)}"})
    assert response.status_code in (200, 401)


def test_lowercase_bearer_scheme_is_accepted(client):
    response = client.get(PATH, headers={"Authorization": f"bearer {token(MANAGER)}"})
    assert response.status_code == 200


@pytest.mark.parametrize(
    "raw",
    [
        "Bearer ñandú".encode("latin-1"),
        b"Bearer \xff\xfe\xfd",
        b"Bearer " + token(MANAGER).encode() + b"\xe9",
    ],
)
def test_non_ascii_bytes_in_header_return_401(client, raw):
    response = client.get(PATH, headers=[(b"authorization", raw)])
    assert response.status_code == 401


def test_two_authorization_headers_never_give_500(client):
    headers = [
        (b"authorization", f"Bearer {token(MANAGER)}".encode()),
        (b"authorization", b"Bearer basura"),
    ]
    assert client.get(PATH, headers=headers).status_code in (200, 401)


# ---------------------------------------------------------------------------------
# Claims del token
# ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"sub": _DROP}, id="sin-sub"),
        pytest.param({"sub": ""}, id="sub-vacio"),
        pytest.param({"sub": 12345}, id="sub-numero"),
        pytest.param({"sub": "rosa"}, id="sub-texto"),
        pytest.param({"sub": f"urn:uuid:{MANAGER}"}, id="sub-urn"),
        pytest.param({"sub": "{" + str(MANAGER) + "}"}, id="sub-llaves"),
        pytest.param({"sub": MANAGER.hex}, id="sub-sin-guiones"),
        pytest.param({"exp": _DROP}, id="sin-exp"),
        pytest.param({"exp": str(NOW + 3600)}, id="exp-texto"),
        pytest.param({"exp": "mañana"}, id="exp-palabra"),
        pytest.param({"exp": True}, id="exp-booleano"),
        pytest.param({"exp": NOW - 3600}, id="exp-vencido"),
        pytest.param({"exp": 10**12}, id="exp-dentro-de-siglos"),
        pytest.param({"nbf": NOW + 3600}, id="nbf-futuro"),
        pytest.param({"nbf": str(NOW)}, id="nbf-texto"),
        pytest.param({"iat": NOW + 3600}, id="iat-futuro"),
        pytest.param({"iat": "ayer"}, id="iat-texto"),
        pytest.param({"aud": _DROP}, id="sin-aud"),
        pytest.param({"aud": "anon"}, id="aud-anon"),
        pytest.param({"aud": ["authenticated", "otra-app"]}, id="aud-lista"),
        pytest.param({"aud": ["otra-app"]}, id="aud-lista-ajena"),
        pytest.param({"aud": None}, id="aud-null"),
        pytest.param({"iss": _DROP}, id="sin-iss"),
        pytest.param({"iss": ISSUER + "/"}, id="iss-con-barra"),
        pytest.param({"iss": "https://proyecto.supabase.co.atacante.com/auth/v1"}, id="iss-ajeno"),
    ],
)
def test_tampered_claims_return_401(client, overrides):
    signed = jwt.encode(_claims(**overrides), _KEY, algorithm="ES256", headers={"kid": "prueba"})
    response = client.get(PATH, headers={"Authorization": f"Bearer {signed}"})
    assert response.status_code == 401


def test_hs256_signed_with_the_public_key_returns_401(client):
    forged = hs256_with_public_key(_claims())
    response = client.get(PATH, headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


@pytest.mark.parametrize(
    "header",
    [
        {"alg": "none"},
        {"alg": "HS256"},
        {"alg": "ES256", "crit": ["exp"]},
        {"alg": "ES256", "jku": "https://atacante.example/jwks.json"},
    ],
)
def test_unsigned_or_tricked_headers_return_401(client, header):
    forged = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(_claims()).encode())}.x"
    response = client.get(PATH, headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_payload_that_is_not_an_object_returns_401(client):
    header = _b64(json.dumps({"alg": "ES256"}).encode())
    forged = f"{header}.{_b64(b'[1, 2, 3]')}.{_b64(b'x' * 64)}"
    assert client.get(PATH, headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_float_exp_like_the_rfc_allows_is_accepted():
    auth = _authenticator()
    signed = jwt.encode(_claims(exp=NOW + 3600.5), _KEY, algorithm="ES256")
    assert auth.user(signed).id == MANAGER


# ---------------------------------------------------------------------------------
# Rol desde public.perfiles
# ---------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["admin", "superusuario", "", "GERENTE_REGIONAL", 1])
def test_unknown_role_falls_back_to_analyst_and_is_not_cached(role):
    calls: list[UUID] = []

    def lookup(user: UUID) -> Any:
        calls.append(user)
        return role

    auth = Authenticator(SUPABASE_URL, roles=lookup, signing_key=lambda _t: _KEY.public_key())
    assert auth.user(token(MANAGER)).role == DEFAULT_ROLE
    assert auth.user(token(MANAGER)).role == DEFAULT_ROLE
    assert len(calls) == 2  # no se guardó en la caché


def test_unknown_role_cannot_open_manager_views():
    app = create_app(_settings())
    with TestClient(app) as c:
        app.state.auth = _authenticator({MANAGER: "admin"})
        response = c.get("/api/v1/planning/zones", headers={"Authorization": _bearer(MANAGER)})
    assert response.status_code == 403


def _bearer(user: UUID) -> str:
    return f"Bearer {token(user)}"


# ---------------------------------------------------------------------------------
# Llaves de Supabase (JWKS) por el camino real de PyJWKClient, sin red
# ---------------------------------------------------------------------------------


def _jwk(public_key: object, algorithm: type, kid: str, alg: str) -> dict[str, object]:
    jwk = algorithm.to_jwk(public_key, as_dict=True)
    return {**jwk, "kid": kid, "alg": alg, "use": "sig"}


JWKS = {
    "keys": [
        _jwk(_KEY.public_key(), ECAlgorithm, "llave-ec", "ES256"),
        _jwk(_RSA_KEY.public_key(), RSAAlgorithm, "llave-rsa", "RS256"),
    ]
}


@pytest.fixture
def jwks_auth(monkeypatch) -> Authenticator:
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _self: JWKS)
    roles: dict[UUID, Role] = {MANAGER: "gerente_regional"}
    return Authenticator(SUPABASE_URL, roles=roles.get)


def test_jwks_accepts_a_token_signed_with_a_published_key(jwks_auth):
    signed = jwt.encode(_claims(), _KEY, algorithm="ES256", headers={"kid": "llave-ec"})
    assert jwks_auth.user(signed).role == "gerente_regional"


@pytest.mark.parametrize(
    "forged",
    [
        pytest.param(
            jwt.encode(_claims(), _KEY, algorithm="ES256", headers={"kid": "desconocida"}),
            id="kid-desconocido",
        ),
        pytest.param(jwt.encode(_claims(), _KEY, algorithm="ES256"), id="sin-kid"),
        pytest.param(hs256_with_public_key(_claims(), kid="llave-ec"), id="hs256-llave-publica"),
        # ES256 en el header pero el kid de una llave RSA: antes daba TypeError (500).
        pytest.param(
            jwt.encode(_claims(), _KEY, algorithm="ES256", headers={"kid": "llave-rsa"}),
            id="es256-con-kid-rsa",
        ),
        pytest.param(
            jwt.encode(_claims(), _RSA_KEY, algorithm="RS256", headers={"kid": "llave-ec"}),
            id="rs256-con-kid-ec",
        ),
    ],
)
def test_jwks_rejects_forged_tokens_without_errors(jwks_auth, forged):
    with pytest.raises(InvalidSessionError):
        jwks_auth.user(forged)


def test_jwks_unreachable_is_auth_unavailable(monkeypatch):
    def down(_self: object) -> object:
        raise jwt.PyJWKClientConnectionError("sin red")

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", down)
    auth = Authenticator(SUPABASE_URL, roles=lambda _u: None)
    signed = jwt.encode(_claims(), _KEY, algorithm="ES256", headers={"kid": "llave-ec"})
    with pytest.raises(AuthUnavailableError):
        auth.user(signed)


def test_mismatched_key_type_over_http_is_401_not_500(monkeypatch):
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _self: JWKS)
    app = create_app(_settings())
    with TestClient(app) as c:
        app.state.auth = Authenticator(SUPABASE_URL, roles=lambda _u: None)
        forged = jwt.encode(_claims(), _KEY, algorithm="ES256", headers={"kid": "llave-rsa"})
        response = c.get(PATH, headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_random_uuid_user_without_profile_is_analyst():
    auth = _authenticator()
    assert auth.user(token(uuid4())).role == DEFAULT_ROLE


def test_analyst_token_reused_with_other_sub_is_rejected():
    """Cambiar el sub de un token válido rompe la firma."""
    header, _payload, signature = token(ANALYST).split(".")
    payload = _b64(json.dumps(_claims(sub=str(MANAGER))).encode())
    with pytest.raises(InvalidSessionError):
        _authenticator().user(f"{header}.{payload}.{signature}")
