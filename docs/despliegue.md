# Despliegue

**Hoy la demo corre en Google Cloud Run** (sección 1): la API y el frontend son dos servicios, sin servidor que mantener. El frontend también se sirve desde Cloudflare Pages como **CrediFlow** (sección 1.1). La guía del VPS con Docker Compose y Caddy (sección 2) queda como alternativa. En los dos casos Supabase sigue en la nube.

## 1. Google Cloud Run

```text
Navegador ──HTTPS──▶ uwuntu-web (nginx + build de Vite) ──▶ uwuntu-api (FastAPI, datos dentro de la imagen) ──▶ Supabase
```

| Servicio | Qué es | Imagen |
| --- | --- | --- |
| `uwuntu-api` | `backend/Dockerfile` con `backend/data` copiado a `/data` y el puerto 8080 | `<región>-docker.pkg.dev/<proyecto>/uwuntu/api:<commit>` |
| `uwuntu-web` | nginx con el build de Vite ([`deploy/cloudrun/`](../deploy/cloudrun/)) | `<región>-docker.pkg.dev/<proyecto>/uwuntu/web:<commit>` |

Región: `southamerica-west1` (Santiago, la más cercana a Trujillo). Los dos servicios escalan a cero cuando nadie los usa: la primera petición después de un rato tarda unos segundos. La API corre con **una sola instancia** (`--max-instances 1`), porque el estado ENFEN también vive en memoria.

### Actualizar (lo de todos los días)

Desde la raíz, con `gcloud` autenticado, `pnpm`, el `.env` de la raíz (para las `VITE_SUPABASE_*`) y los Parquet en `backend/data/processed/`:

```bash
GCP_PROJECT=<proyecto> deploy/cloudrun/desplegar.sh        # API y frontend
GCP_PROJECT=<proyecto> deploy/cloudrun/desplegar.sh api    # solo la API
GCP_PROJECT=<proyecto> deploy/cloudrun/desplegar.sh web    # solo el frontend
```

El script arma las imágenes con Cloud Build, las etiqueta con el commit y cambia **solo la imagen** de cada servicio: variables, secretos y límites se conservan. Sin los Parquet, la API usa `backend/data/fallback/` (regla 9), así que funciona igual, pero conviene correr los ETL antes.

### Crear los servicios (una vez por proyecto)

```bash
P=<proyecto>; R=southamerica-west1
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com --project $P
gcloud artifacts repositories create uwuntu --repository-format=docker --location=$R --project $P

# Secretos: el valor se lee del .env sin mostrarlo (repetir con SUPABASE_SECRET_KEY y LLM_API_KEY)
grep '^DATABASE_URL=' .env | cut -d= -f2- | tr -d '"\n' | gcloud secrets create uwuntu-database-url --data-file=- --project $P

# Cuenta de servicio de la API: solo puede leer sus tres secretos
gcloud iam service-accounts create uwuntu-api --project $P
for s in uwuntu-database-url uwuntu-supabase-secret-key uwuntu-llm-api-key; do
  gcloud secrets add-iam-policy-binding $s --project $P --role=roles/secretmanager.secretAccessor \
    --member=serviceAccount:uwuntu-api@$P.iam.gserviceaccount.com
done
```

Primer despliegue de la API: armar la imagen con el script (`desplegar.sh api` falla en el `run deploy` porque el servicio aún no existe, pero la imagen ya queda en el repositorio) y crear el servicio con todo:

```bash
gcloud run deploy uwuntu-api --project $P --region $R --image $R-docker.pkg.dev/$P/uwuntu/api:<commit> \
  --service-account uwuntu-api@$P.iam.gserviceaccount.com \
  --set-secrets DATABASE_URL=uwuntu-database-url:latest,SUPABASE_SECRET_KEY=uwuntu-supabase-secret-key:latest,LLM_API_KEY=uwuntu-llm-api-key:latest \
  --env-vars-file <variables sin secretos de .env.equipo, en YAML, con DATA_DIR=/data> \
  --memory 1Gi --cpu 1 --min-instances 0 --max-instances 1 --timeout 300 --allow-unauthenticated
```

Después, `desplegar.sh web` (también falla solo en el `run deploy` la primera vez; crear `uwuntu-web` con `gcloud run deploy uwuntu-web --image ... --memory 256Mi --allow-unauthenticated`) y, al final, abrirle CORS a la URL del frontend:

```bash
gcloud run services update uwuntu-api --project $P --region $R --update-env-vars FRONTEND_ORIGIN=https://<url-del-frontend>
```

`FRONTEND_ORIGIN` acepta varios orígenes separados por coma (por ejemplo, el frontend de Cloud Run y el de Cloudflare Pages). Como `gcloud` también separa las variables con coma, se le cambia el separador con `^;^`:

```bash
gcloud run services update uwuntu-api --project $P --region $R \
  --update-env-vars "^;^FRONTEND_ORIGIN=https://uwuntu-web-<número>.$R.run.app,https://crediflow.pages.dev"
```

`--allow-unauthenticated` solo abre el acceso de Cloud Run: la API sigue pidiendo la sesión de Supabase (401 sin token).

### Si algo falla

- **Errores de CORS en el navegador:** Cloud Run da a cada servicio dos URL (`<servicio>-<número>.<región>.run.app` y `<servicio>-<hash>-<código>.a.run.app`). Hay que entrar al frontend por una que esté en `FRONTEND_ORIGIN`, o agregar la otra separada por coma.
- **La red bloquea `*.run.app`:** usar el frontend de Cloudflare Pages (sección 1.1). Cloud Run no permite mapear un dominio directamente en `southamerica-west1`.
- **Logs:** `gcloud logging read 'resource.labels.service_name="uwuntu-api"' --project $P --limit 50`.

### 1.1. Frontend en Cloudflare Pages (CrediFlow)

```text
Navegador ──HTTPS──▶ crediflow-6od.pages.dev ──┬─ archivos del build de Vite
                                               └─ /api/* ──▶ uwuntu-api (Cloud Run)
```

El mismo frontend se sirve gratis en **https://crediflow-6od.pages.dev** (el nombre `crediflow.pages.dev` ya estaba tomado). Una Pages Function ([`deploy/cloudflare/functions/api/[[path]].js`](../deploy/cloudflare/functions/api/[[path]].js)) reenvía `/api/*` a la API en Cloud Run: el navegador solo habla con `pages.dev`, así que funciona aunque la red bloquee `*.run.app` y no necesita CORS. La URL de la API se puede cambiar con la variable `API_ORIGIN` del proyecto de Pages.

Para publicar una versión nueva (desde PowerShell: en Git Bash, `/api/v1` se convierte en una ruta de Windows):

```powershell
cd frontend; $env:VITE_API_URL = "/api/v1"; pnpm build; cd ..\deploy\cloudflare
npx -y wrangler@4 pages deploy ..\..\frontend\dist --project-name crediflow --branch main
```

El `deploy` se corre **desde `deploy/cloudflare/`**, para que Wrangler suba también la carpeta `functions/`. El proyecto de Pages está en la cuenta de Cloudflare de JuanDiego; para que otro publique, hay que invitarlo a la cuenta. En Supabase Auth, la URL de Pages tiene que estar en *Authentication → URL Configuration*.

---

## 2. VPS con Docker Compose

La API corre en el VPS con Docker Compose, detrás de **Caddy**, que se encarga del HTTPS: saca y renueva solo el certificado de Let's Encrypt. Supabase sigue en la nube; el VPS solo corre la API y lee los datos procesados.

```text
Internet ──443──▶ Caddy (deploy/Caddyfile) ──red interna──▶ api:8000 (backend/Dockerfile)
                                                              │
                                     backend/data (solo lectura): processed/, duckdb/, fallback/
```

Archivos: [`compose.yaml`](../compose.yaml) (la API), [`compose.prod.yaml`](../compose.prod.yaml) (agrega Caddy y cierra el puerto 8000) y [`deploy/Caddyfile`](../deploy/Caddyfile).

---

### 2.1. Antes de empezar

- Un VPS con Linux (Ubuntu 24.04 o Debian 12), acceso por SSH y al menos 2 GB de RAM.
- Un **dominio o subdominio para la API** (p. ej. `api.uwuntu.pe`) con un registro **A** que apunte a la IP del VPS. Sin esto, Caddy no puede sacar el certificado.
- La **clave de dotenvx** (`DOTENV_PRIVATE_KEY_EQUIPO`, ver [entorno.md](entorno.md)).
- La **URL del frontend desplegado**, para CORS.

### 2.2. Preparar el VPS (una vez)

```bash
# Docker y Compose (script oficial de Docker)
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"        # cerrar sesión y volver a entrar

# Node, solo para descifrar el .env con dotenvx
sudo apt-get install -y nodejs npm

# Firewall: SSH, HTTP (para el certificado y la redirección) y HTTPS
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443 && sudo ufw enable
```

### 2.3. Código y variables

```bash
git clone https://github.com/MegaloIV/cajathon2026_uwuntu.git && cd cajathon2026_uwuntu

export DOTENV_PRIVATE_KEY_EQUIPO="<clave>"
npx -y @dotenvx/dotenvx@2.38.2 decrypt -f .env.equipo --stdout --no-armor --no-native > .env
chmod 600 .env

# Lo propio del VPS: dominio de la API y origen del frontend desplegado
echo "API_DOMAIN=api.uwuntu.pe" >> .env
sed -i 's|^FRONTEND_ORIGIN=.*|FRONTEND_ORIGIN=https://<url-del-frontend>|' .env
```

`API_DOMAIN` y el `FRONTEND_ORIGIN` de producción no van en `.env.equipo`, porque en local se usan otros valores.

### 2.4. Datos

Los Parquet de `backend/data/processed/` no se versionan: se generan con los scripts de ETL ([backend/scripts/README.md](../backend/scripts/README.md)). Lo más rápido es copiarlos desde una máquina donde ya se corrieron:

```bash
# Desde tu máquina, en la raíz del repositorio
rsync -av backend/data/processed/ <usuario>@<ip-del-vps>:~/cajathon2026_uwuntu/backend/data/processed/
```

Después, en el VPS, se arma el catálogo DuckDB:

```bash
HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose --profile etl run --rm duckdb-catalogo
```

`backend/data/fallback/` sí está en el repositorio: es el respaldo si faltan los Parquet o Supabase no responde (regla 9).

### 2.5. Levantar

```bash
docker compose -f compose.yaml -f compose.prod.yaml up --build -d
docker compose -f compose.yaml -f compose.prod.yaml ps      # api y caddy en "healthy" / "running"
```

Comprobar:

```bash
curl https://api.uwuntu.pe/health                     # {"status":"ok"}
curl https://api.uwuntu.pe/api/v1/enfen/status
curl -I http://api.uwuntu.pe/health                   # 308: redirige a HTTPS
```

La documentación interactiva queda en `https://<API_DOMAIN>/docs`. Esa URL es la que se le entrega al equipo de React (`VITE_API_URL`).

### 2.6. Operación

| Qué | Comando |
| --- | --- |
| Actualizar a lo último de `main` | `git pull && docker compose -f compose.yaml -f compose.prod.yaml up --build -d` |
| Logs de la API | `docker compose -f compose.yaml -f compose.prod.yaml logs -f api` |
| Logs de Caddy (certificado, accesos) | `docker compose -f compose.yaml -f compose.prod.yaml logs -f caddy` |
| Reiniciar la API (p. ej. tras actualizar datos) | `docker compose -f compose.yaml -f compose.prod.yaml restart api` |
| Apagar | `docker compose -f compose.yaml -f compose.prod.yaml down` |
| Volver a una versión anterior | `git checkout <commit> && docker compose -f compose.yaml -f compose.prod.yaml up --build -d` |

Para no repetir los `-f`: `export COMPOSE_FILE=compose.yaml:compose.prod.yaml` en el `~/.bashrc` del VPS.

**No borrar el volumen `caddy_data`:** guarda los certificados, y Let's Encrypt limita cuántos se pueden emitir por semana para el mismo dominio.

### 2.7. Si algo falla

- **Caddy no saca el certificado:** el registro A todavía no apunta al VPS (puede tardar en propagarse) o los puertos 80/443 están cerrados en el firewall del proveedor. Revisar `logs caddy`.
- **El frontend recibe errores de CORS:** `FRONTEND_ORIGIN` no coincide exactamente con la URL del frontend (protocolo, dominio y puerto, sin `/` al final). Cambiarlo en `.env` y reiniciar la API.
- **`/health` responde pero los datos son de demostración:** faltan los Parquet en `backend/data/processed/` (paso 4); las respuestas lo avisan en `notices`.
- **Supabase no responde:** la API sigue funcionando con el respaldo (regla 9) y lo avisa en `notices`.

### 2.8. Prueba local de la configuración de producción

Con `API_DOMAIN=localhost`, Caddy firma el certificado con su autoridad interna y se puede probar todo en la propia máquina (`curl -k`):

```bash
API_DOMAIN=localhost docker compose -f compose.yaml -f compose.prod.yaml up -d --wait
curl -k https://localhost/health
API_DOMAIN=localhost docker compose -f compose.yaml -f compose.prod.yaml down
```
