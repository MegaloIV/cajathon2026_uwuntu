#!/usr/bin/env bash
# Despliega la API y el frontend en Cloud Run (docs/despliegue.md, sección "Google Cloud Run").
#
#   GCP_PROJECT=<proyecto> deploy/cloudrun/desplegar.sh           # API y frontend
#   GCP_PROJECT=<proyecto> deploy/cloudrun/desplegar.sh api       # solo la API
#   GCP_PROJECT=<proyecto> deploy/cloudrun/desplegar.sh web       # solo el frontend
#
# Actualiza servicios que ya existen: la primera vez (secretos, cuenta de servicio,
# variables) se hace a mano con los pasos de la guía. Cambia solo la imagen; las variables,
# los secretos y los límites de cada servicio se conservan.
#
# La imagen de la API lleva dentro backend/data (processed/, duckdb/, fallback/, demo/):
# Cloud Run no monta el volumen de datos como Docker Compose. El frontend se compila con
# las VITE_SUPABASE_* del .env de la raíz y con la URL de la API desplegada.
set -euo pipefail

: "${GCP_PROJECT:?Falta GCP_PROJECT: el proyecto de Google Cloud donde están los servicios}"
REGION="${GCP_REGION:-southamerica-west1}"
WHAT="${1:-todo}"

ROOT="$(git rev-parse --show-toplevel)"
HERE="$ROOT/deploy/cloudrun"
VERSION="$(git -C "$ROOT" rev-parse --short HEAD)"
REPO="$REGION-docker.pkg.dev/$GCP_PROJECT/uwuntu"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

gc() { gcloud --project "$GCP_PROJECT" "$@"; }

# La URL con el número del proyecto (<servicio>-<número>.<región>.run.app): es la que va
# en FRONTEND_ORIGIN, así que es la que se usa y se entrega. Cloud Run da además otra con
# un hash, que funciona igual pero no pasa el CORS de la API.
service_url() {
  gc run services describe "$1" --region "$REGION" --format=json |
    python3 -c 'import json, sys
urls = json.loads(json.load(sys.stdin)["metadata"]["annotations"]["run.googleapis.com/urls"])
print(urls[0])'
}

deploy_api() {
  local ctx="$WORK/api" image="$REPO/api:$VERSION"
  mkdir -p "$ctx/data"
  cp -r "$ROOT/backend/app" "$ROOT/backend/pyproject.toml" "$ROOT/backend/uv.lock" "$ctx/"
  for dir in processed duckdb fallback demo; do
    if [ -d "$ROOT/backend/data/$dir" ]; then cp -r "$ROOT/backend/data/$dir" "$ctx/data/"; fi
  done
  find "$ctx" -name __pycache__ -prune -exec rm -rf {} +

  # El mismo Dockerfile del backend, con los datos dentro y el puerto 8080 de Cloud Run.
  sed -e 's#^COPY --chown=api:api app ./app$#&\nCOPY --chown=api:api data /data#' \
    -e 's#8000#8080#g' "$ROOT/backend/Dockerfile" >"$ctx/Dockerfile"
  if ! grep -q 'COPY --chown=api:api data /data' "$ctx/Dockerfile"; then
    echo "backend/Dockerfile cambió: no se pudo agregar la copia de los datos" >&2
    exit 1
  fi

  # BuildKit hace falta por los --mount=type=cache del Dockerfile.
  cat >"$ctx/cloudbuild.yaml" <<YAML
steps:
  - name: gcr.io/cloud-builders/docker
    env: ["DOCKER_BUILDKIT=1"]
    args: ["build", "-t", "$image", "."]
images: ["$image"]
YAML
  gc builds submit "$ctx" --region "$REGION" --config "$ctx/cloudbuild.yaml"
  gc run deploy uwuntu-api --image "$image" --region "$REGION"
}

deploy_web() {
  local ctx="$WORK/web" image="$REPO/web:$VERSION" api_url
  api_url="$(service_url uwuntu-api)"
  mkdir -p "$ctx"
  (cd "$ROOT/frontend" && pnpm install --frozen-lockfile &&
    VITE_API_URL="$api_url/api/v1" pnpm exec vite build --outDir "$ctx/dist" --emptyOutDir)
  cp "$HERE/web.Dockerfile" "$ctx/Dockerfile"
  cp "$HERE/nginx.conf" "$ctx/"
  gc builds submit "$ctx" --region "$REGION" --tag "$image"
  gc run deploy uwuntu-web --image "$image" --region "$REGION"
}

case "$WHAT" in
  api) deploy_api ;;
  web) deploy_web ;;
  todo) deploy_api && deploy_web ;;
  *) echo "Uso: desplegar.sh [api|web|todo]" >&2 && exit 2 ;;
esac

echo "API:      $(service_url uwuntu-api)"
echo "Frontend: $(service_url uwuntu-web)"
