# Despliegue en el VPS

La API corre en el VPS con Docker Compose, detrás de **Caddy**, que se encarga del HTTPS: saca y renueva solo el certificado de Let's Encrypt. Supabase sigue en la nube; el VPS solo corre la API y lee los datos procesados.

```text
Internet ──443──▶ Caddy (deploy/Caddyfile) ──red interna──▶ api:8000 (backend/Dockerfile)
                                                              │
                                     backend/data (solo lectura): processed/, duckdb/, fallback/
```

Archivos: [`compose.yaml`](../compose.yaml) (la API), [`compose.prod.yaml`](../compose.prod.yaml) (agrega Caddy y cierra el puerto 8000) y [`deploy/Caddyfile`](../deploy/Caddyfile).

---

## 1. Antes de empezar

- Un VPS con Linux (Ubuntu 24.04 o Debian 12), acceso por SSH y al menos 2 GB de RAM.
- Un **dominio o subdominio para la API** (p. ej. `api.uwuntu.pe`) con un registro **A** que apunte a la IP del VPS. Sin esto, Caddy no puede sacar el certificado.
- La **clave de dotenvx** (`DOTENV_PRIVATE_KEY_EQUIPO`, ver [entorno.md](entorno.md)).
- La **URL del frontend desplegado**, para CORS.

## 2. Preparar el VPS (una vez)

```bash
# Docker y Compose (script oficial de Docker)
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"        # cerrar sesión y volver a entrar

# Node, solo para descifrar el .env con dotenvx
sudo apt-get install -y nodejs npm

# Firewall: SSH, HTTP (para el certificado y la redirección) y HTTPS
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443 && sudo ufw enable
```

## 3. Código y variables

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

## 4. Datos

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

## 5. Levantar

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

## 6. Operación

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

## 7. Si algo falla

- **Caddy no saca el certificado:** el registro A todavía no apunta al VPS (puede tardar en propagarse) o los puertos 80/443 están cerrados en el firewall del proveedor. Revisar `logs caddy`.
- **El frontend recibe errores de CORS:** `FRONTEND_ORIGIN` no coincide exactamente con la URL del frontend (protocolo, dominio y puerto, sin `/` al final). Cambiarlo en `.env` y reiniciar la API.
- **`/health` responde pero los datos son de demostración:** faltan los Parquet en `backend/data/processed/` (paso 4); las respuestas lo avisan en `notices`.
- **Supabase no responde:** la API sigue funcionando con el respaldo (regla 9) y lo avisa en `notices`.

## 8. Prueba local de la configuración de producción

Con `API_DOMAIN=localhost`, Caddy firma el certificado con su autoridad interna y se puede probar todo en la propia máquina (`curl -k`):

```bash
API_DOMAIN=localhost docker compose -f compose.yaml -f compose.prod.yaml up -d --wait
curl -k https://localhost/health
API_DOMAIN=localhost docker compose -f compose.yaml -f compose.prod.yaml down
```
