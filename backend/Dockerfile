# API del backend (FastAPI + motor). Se construye desde el compose.yaml de la raíz:
#   docker compose up --build
#
# Dos etapas: la primera instala las dependencias con uv a partir de uv.lock; la segunda
# solo copia el entorno ya instalado y el código, sin uv ni herramientas de desarrollo.

# --- Etapa 1: dependencias -------------------------------------------------------------
FROM python:3.13-slim-bookworm AS deps

# Misma versión de uv que en local, para que lea uv.lock igual.
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /build

# Solo pyproject.toml y uv.lock: si el código cambia pero las dependencias no, esta capa
# queda en caché y la imagen se reconstruye en segundos.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --locked --no-dev --no-install-project

# --- Etapa 2: ejecución ----------------------------------------------------------------
FROM python:3.13-slim-bookworm

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data

# Usuario sin privilegios: la API no necesita ser root.
RUN groupadd --system --gid 1000 api && useradd --system --uid 1000 --gid api --no-create-home api

COPY --from=deps /opt/venv /opt/venv
WORKDIR /srv
COPY --chown=api:api app ./app

USER api
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

# Un solo proceso: el estado ENFEN vive en memoria hasta que se guarde en Supabase
# (bloque 1). Con varios workers, cada uno tendría su propio estado.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
