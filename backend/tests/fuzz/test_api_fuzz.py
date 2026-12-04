"""Fuzz de toda la API con schemathesis: sin 500, respuestas conformes al OpenAPI y 4xx
ante entradas inválidas.

La app corre con la sesión exigida (como en producción) y un verificador con una llave de
prueba: así schemathesis también revisa que sin token responda 401. Sin red, Supabase ni
LLM: catálogo de demostración (`offline_settings`) y evaluaciones en memoria.

Los casos válidos según el esquema se "reparan" antes de enviarlos (`_repair`) para que
lleguen al motor: el OpenAPI no puede decir qué giros y zonas existen (dependen del
catálogo cargado) ni las reglas entre campos (meses en una sola lista, deuda ≥ saldo,
gracia < plazo). Sin eso, casi todos morirían en un 422 antes de calcular nada.

`-m lento` corre la variante con más ejemplos, que incluye `POST /portfolio/simulation`.
"""

import time
import zlib
from collections.abc import Iterator
from typing import Any, cast
from uuid import UUID, uuid4

import jwt
import pytest
import schemathesis
from cryptography.hazmat.primitives.asymmetric import ec
from hypothesis import HealthCheck, settings
from schemathesis.checks import allow_header_conformance
from schemathesis.python.asgi import ASGIApp, ASGIClient

from app.api.auth import Authenticator
from app.api.deps import get_evaluation_store, get_restructuring_store
from app.datasets.context import load_data
from app.db.profiles import Role
from app.main import create_app
from tests.api.conftest import NO_DATA_DIR, offline_settings
from tests.api.test_evaluations import MemoryStore
from tests.api.test_restructuring_requests import MemoryStore as RestructuringMemoryStore

SUPABASE_URL = "https://fuzz.supabase.co"
MANAGER = uuid4()  # gerente: también ve la planificación y la cartera
_KEY = ec.generate_private_key(ec.SECP256R1())

# POST /portfolio/simulation tarda 2-3 s por llamada: va solo en la variante lenta.
SLOW_PATH = "/api/v1/portfolio/simulation"

# Checks de schemathesis que no aplican:
# - allow_header_conformance (ST205): un 405 de Starlette lista en `Allow` solo los métodos
#   de la primera ruta con ese camino (GET y PUT de /enfen/status son dos rutas). Es del
#   framework, no del contrato, y el frontend nunca manda métodos no documentados.
EXCLUDED_CHECKS = [allow_header_conformance]

_DEMO = load_data(NO_DATA_DIR)  # el mismo catálogo de demostración que carga la app
BUSINESS_TYPES = [b.id for b in _DEMO.business_types]
ZONES = [z.id for z in _DEMO.zones]


def _roles(user: UUID) -> Role | None:
    return "gerente" if user == MANAGER else None


def _token() -> str:
    now = int(time.time())
    claims = {
        "sub": str(MANAGER),
        "aud": "authenticated",
        "iss": SUPABASE_URL + "/auth/v1",
        "role": "authenticated",
        "iat": now,
        "exp": now + 3600,
    }
    return jwt.encode(claims, _KEY, algorithm="ES256", headers={"kid": "fuzz"})


app = create_app(
    offline_settings().model_copy(update={"auth_required": True, "supabase_url": SUPABASE_URL})
)
app.dependency_overrides[get_evaluation_store] = MemoryStore
app.dependency_overrides[get_restructuring_store] = RestructuringMemoryStore
schema = schemathesis.openapi.from_asgi("/openapi.json", app)


@schema.auth()
class SupabaseSession:
    """Sesión válida de gerente en cada caso; schemathesis la quita para probar el 401."""

    def get(self, case: schemathesis.Case, ctx: schemathesis.AuthContext) -> str:
        return _token()

    def set(self, case: schemathesis.Case, data: str, ctx: schemathesis.AuthContext) -> None:
        case.headers["Authorization"] = f"Bearer {data}"


@pytest.fixture
def client() -> Iterator[ASGIClient]:
    # Por test: schemathesis apaga el lifespan al terminar cada uno y el siguiente lo vuelve
    # a arrancar con el verificador real (que buscaría las llaves en la red).
    # El tipo ASGIApp de schemathesis es más angosto que el de Starlette; en ejecución es el mismo.
    with ASGIClient(cast("ASGIApp", app)) as c:
        app.state.auth = Authenticator(
            SUPABASE_URL, roles=_roles, signing_key=lambda _token: _KEY.public_key()
        )
        yield c


def _pick(value: object, ids: list[str]) -> str:
    """Un id válido del catálogo, siempre el mismo para el mismo valor generado."""
    return ids[zlib.crc32(str(value).encode()) % len(ids)]


def _repair_profile(profile: dict[str, Any]) -> None:
    """Saca de los meses fuertes los flojos o sin ingreso; el mes evaluado, con ingreso."""
    strong = profile.get("strong_months")
    if isinstance(strong, list):
        others = [*profile.get("weak_months", []), *profile.get("no_income_months", [])]
        profile["strong_months"] = [m for m in strong if m not in others]
    if profile.get("evaluation_month") in profile.get("no_income_months", []):
        profile["evaluation_month"] = None


def _repair(body: dict[str, Any]) -> None:
    """Ajusta un cuerpo válido según el esquema a las reglas que el OpenAPI no expresa."""
    if "business_type" in body and body["business_type"] is not None:
        body["business_type"] = _pick(body["business_type"], BUSINESS_TYPES)
    if "zone" in body:
        body["zone"] = _pick(body["zone"], ZONES)
    if "zone_id" in body:  # zona del negocio de la solicitud de reprogramación
        body["zone_id"] = _pick(body["zone_id"], ZONES)
    if isinstance(body.get("zones"), list):
        body["zones"] = sorted({_pick(z, ZONES) for z in body["zones"]})
    if isinstance(body.get("profile"), dict):
        _repair_profile(body["profile"])
    if "total_debt" in body and "outstanding_principal" in body:
        body["total_debt"] = max(body["total_debt"], body["outstanding_principal"])
    if "grace_months" in body and "refinance_term_months" in body:
        body["grace_months"] = min(body["grace_months"], body["refinance_term_months"] - 1)
    # Reprogramación: solo a pedido del cliente y, para confirmar, con la central revisada.
    if "client_requested" in body:
        body["client_requested"] = True
    if isinstance(body.get("evaluation"), dict):
        _repair(body["evaluation"])
    if "chosen_kind" in body:  # reprogramar depende de la cuota pagable; refinanciar, no
        body["chosen_kind"] = "refinance"
    if body.get("action") == "confirm":
        body["overindebtedness_checked"] = True


def _call(case: schemathesis.Case, client: ASGIClient) -> None:
    if case.meta is not None and case.meta.generation.mode.is_positive:
        if isinstance(case.body, dict):
            _repair(case.body)
            # La marca de la central de riesgos es solo de la reprogramación, no del plan B.
            if case.path.endswith("/plan-b"):
                case.body.pop("overindebtedness_checked", None)
        if case.query and "zone" in case.query:
            case.query["zone"] = _pick(case.query["zone"], ZONES)
    case.call_and_validate(session=client, excluded_checks=EXCLUDED_CHECKS)


_SETTINGS: dict[str, Any] = {
    "deadline": None,
    "suppress_health_check": [HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
}


@schema.exclude(path=SLOW_PATH).parametrize()
@settings(max_examples=25, **_SETTINGS)
def test_api_fuzz(case: schemathesis.Case, client: ASGIClient) -> None:
    _call(case, client)


@pytest.mark.lento
@schema.exclude(path=SLOW_PATH).parametrize()
@settings(max_examples=300, **_SETTINGS)
def test_api_fuzz_many_examples(case: schemathesis.Case, client: ASGIClient) -> None:
    _call(case, client)


@pytest.mark.lento
@schema.include(path=SLOW_PATH).parametrize()
@settings(max_examples=15, **_SETTINGS)
def test_portfolio_simulation_fuzz(case: schemathesis.Case, client: ASGIClient) -> None:
    _call(case, client)
