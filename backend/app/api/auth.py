"""Sesión de Supabase Auth en cada petición: verifica el token y averigua el rol.

El frontend inicia sesión con Supabase Auth y manda `Authorization: Bearer <access_token>`.
La API verifica la firma con las llaves públicas del proyecto (JWKS, ES256): no necesita
ningún secreto. El rol y la región salen de `public.perfiles` (los asigna el equipo, no el
usuario).

Permisos por rol:
- asesor: evalúa clientes y lleva el plan B de **sus** evaluaciones.
- gerente (de negocios o regional): además, planificación por zona, cartera, cambiar el
  estado ENFEN y ver todas las evaluaciones.
- región (`perfiles.region`): null ve todo (gerente de negocios); con valor (gerente
  regional), planificación, cartera, exposición y evaluaciones se limitan a esa región.

Con `AUTH_REQUIRED=false` (solo en local y en los tests) no se pide token y la petición
entra como un usuario local con todos los permisos.
"""

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import OperationalError
from psycopg_pool import PoolTimeout

from app.config import Settings, get_settings
from app.db.pool import Pool
from app.db.profiles import ROLES, Profile, Role, fetch_profile

logger = logging.getLogger(__name__)

MANAGER_ROLES: tuple[Role, ...] = ("gerente",)
DEFAULT_ROLE: Role = "asesor"  # el de menos permisos, si no se puede leer el perfil
ALGORITHMS = ["ES256", "RS256"]  # llaves asimétricas de Supabase Auth
AUDIENCE = "authenticated"
LEEWAY_SECONDS = 30  # tolerancia a relojes desfasados
ROLE_CACHE_SECONDS = 300  # un cambio de rol o de región se nota a los 5 minutos, como mucho
MAX_TOKEN_LENGTH = 16_384  # un access_token de Supabase mide ~1 KB; más es basura
# Supabase Auth permite sesiones de hasta una semana: un `exp` más lejano no es suyo.
MAX_TOKEN_LIFETIME_SECONDS = 7 * 24 * 3600

NOT_CONFIGURED = "La API exige sesión (AUTH_REQUIRED) pero no tiene SUPABASE_URL para verificarla."
AUTH_DOWN = "No se pudieron leer las llaves de Supabase Auth. Intenta de nuevo en un momento."


@dataclass(frozen=True)
class CurrentUser:
    """Quién hace la petición. `id` es None solo con AUTH_REQUIRED=false.

    `region` None: ve todas las regiones; con valor (gerente regional), solo esa.
    """

    id: UUID | None
    role: Role
    region: str | None = None

    @property
    def is_manager(self) -> bool:
        return self.role in MANAGER_ROLES


LOCAL_USER = CurrentUser(id=None, role="gerente")


class InvalidSessionError(Exception):
    """Token ausente, vencido, mal firmado o de otro proyecto."""


class AuthUnavailableError(Exception):
    """No se pudieron descargar las llaves públicas de Supabase Auth."""


class Authenticator:
    """Verifica tokens de Supabase Auth y resuelve el rol y la región (con caché corta).

    `roles` devuelve el perfil del usuario (`Profile`) o solo su rol (sin región).
    """

    def __init__(
        self,
        supabase_url: str,
        roles: Callable[[UUID], Profile | Role | None],
        signing_key: Callable[[str], Any] | None = None,
    ) -> None:
        self.issuer = supabase_url.rstrip("/") + "/auth/v1"
        if signing_key is None:
            jwks = jwt.PyJWKClient(
                f"{self.issuer}/.well-known/jwks.json", cache_keys=True, lifespan=3600, timeout=5
            )
            signing_key = lambda token: jwks.get_signing_key_from_jwt(token).key  # noqa: E731
        self._signing_key = signing_key
        self._roles = roles
        self._profile_cache: dict[UUID, tuple[Profile, float]] = {}

    def user(self, token: str) -> CurrentUser:
        """El usuario del token; `InvalidSessionError` o `AuthUnavailableError` si no se puede."""
        if not token or len(token) > MAX_TOKEN_LENGTH or not token.isascii():
            raise InvalidSessionError("Token vacío, demasiado largo o con caracteres no ASCII")
        try:
            key = self._signing_key(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=ALGORITHMS,
                audience=AUDIENCE,
                issuer=self.issuer,
                leeway=LEEWAY_SECONDS,
                options={"require": ["exp", "sub", "aud", "iss"]},
            )
            user_id = _strict_claims(claims)
        except jwt.PyJWKClientConnectionError as e:
            raise AuthUnavailableError(str(e)) from e
        # PyJWTError cubre todo lo de PyJWT (también InvalidKeyError); TypeError sale cuando
        # el `alg` del token no corresponde al tipo de la llave (p. ej. ES256 con una RSA).
        except (jwt.PyJWTError, ValueError, TypeError) as e:
            raise InvalidSessionError(str(e)) from e
        profile = self._profile(user_id)
        return CurrentUser(id=user_id, role=profile.role, region=profile.region)

    def _profile(self, user_id: UUID) -> Profile:
        cached = self._profile_cache.get(user_id)
        if cached is not None and cached[1] > time.monotonic():
            return cached[0]
        found = self._roles(user_id)
        profile = found if isinstance(found, Profile) else Profile(found) if found else None
        if profile is None or profile.role not in ROLES:
            if profile is not None:
                logger.warning("Rol desconocido para %s: se usa %s", user_id, DEFAULT_ROLE)
            # No se guarda: se vuelve a intentar en la próxima petición.
            return Profile(DEFAULT_ROLE)
        self._profile_cache[user_id] = (profile, time.monotonic() + ROLE_CACHE_SECONDS)
        return profile


def _strict_claims(claims: dict[str, Any]) -> UUID:
    """Revisa lo que PyJWT deja pasar y devuelve el id del usuario.

    PyJWT acepta `exp` como texto ("1700000000"), `aud` como lista y `sub` en cualquier
    formato de UUID. Supabase Auth siempre emite fechas numéricas, `aud` como texto y `sub`
    como UUID canónico: cualquier otra cosa se rechaza (`ValueError`).
    """
    for name in ("exp", "iat", "nbf"):
        value = claims.get(name)
        if name in claims and (isinstance(value, bool) or not isinstance(value, int | float)):
            raise ValueError(f"La fecha {name} del token no es numérica")
    if claims["exp"] > time.time() + MAX_TOKEN_LIFETIME_SECONDS:
        raise ValueError("El token vence demasiado lejos en el futuro")
    if claims["aud"] != AUDIENCE:
        raise ValueError("El token no es de una sesión de usuario (aud)")
    sub = claims["sub"]
    if not isinstance(sub, str):
        raise ValueError("El sub del token no es un texto")
    user_id = UUID(sub)
    if str(user_id) != sub.lower():
        raise ValueError("El sub del token no es un UUID canónico")
    return user_id


def pool_roles(pool: Pool | None) -> Callable[[UUID], Profile | None]:
    """Lee el rol y la región de `public.perfiles`; None (→ asesor) sin base o sin perfil."""

    def lookup(user_id: UUID) -> Profile | None:
        if pool is None:
            return None
        try:
            with pool.connection() as conn:
                profile = fetch_profile(conn, user_id)
        except (OperationalError, PoolTimeout):
            logger.warning("Supabase no respondió al leer el rol: se usa %s", DEFAULT_ROLE)
            return None
        if profile is None:
            logger.warning(
                "El usuario %s no tiene perfil con rol: se usa %s", user_id, DEFAULT_ROLE
            )
        return profile

    return lookup


def create_authenticator(settings: Settings, pool: Pool | None) -> Authenticator | None:
    """El verificador de sesiones, o None si falta SUPABASE_URL."""
    if not settings.supabase_url:
        if settings.auth_required:
            logger.error(NOT_CONFIGURED)
        return None
    return Authenticator(settings.supabase_url, pool_roles(pool))


_bearer = HTTPBearer(auto_error=False, description="access_token de la sesión de Supabase Auth")


def current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    """El usuario de la petición: 401 sin token válido, 503 si no se puede verificar."""
    if not settings.auth_required:
        return LOCAL_USER
    authenticator: Authenticator | None = getattr(request.app.state, "auth", None)
    if authenticator is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=NOT_CONFIGURED)
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Falta iniciar sesión: envía el token de Supabase Auth.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return authenticator.user(credentials.credentials)
    except InvalidSessionError as e:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="La sesión no es válida o venció: vuelve a iniciar sesión.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e
    except AuthUnavailableError as e:
        logger.warning("No se pudieron leer las llaves de Supabase Auth", exc_info=True)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=AUTH_DOWN) from e


CurrentUserDep = Annotated[CurrentUser, Depends(current_user)]


def require_roles(roles: Iterable[Role]) -> Callable[[CurrentUser], CurrentUser]:
    """Dependencia que deja pasar solo a esos roles (403 a los demás)."""
    allowed = tuple(roles)

    def check(user: CurrentUserDep) -> CurrentUser:
        if user.role not in allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail=f"Tu rol ({user.role}) no tiene acceso: es para {', '.join(allowed)}.",
            )
        return user

    return check


require_manager = require_roles(MANAGER_ROLES)
ManagerDep = Annotated[CurrentUser, Depends(require_manager)]
