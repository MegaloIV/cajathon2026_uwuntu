# Variables de entorno compartidas (dotenvx)

Las variables del backend (cadena de Supabase, API key del LLM, parámetros) se comparten **cifradas dentro del repositorio**, en [`.env.equipo`](../.env.equipo). Se sincronizan con `git pull`, como cualquier otro archivo.

- **No hay que instalar nada:** dotenvx corre con `npx`, que viene con Node.
- **Los valores secretos van cifrados** (`encrypted:...`). Sin la clave nadie puede leerlos, aunque vea el repositorio.
- **Los no secretos** (puertos, parámetros, rutas) van en texto plano para que se puedan leer y revisar en los PR.

| Archivo | ¿En git? | Qué es |
| --- | --- | --- |
| `.env.equipo` | ✅ Sí | Variables del equipo; las secretas, cifradas |
| `.env.keys` | ❌ **Nunca** | Clave privada para descifrar. Se pasa una sola vez por un canal seguro |
| `.env` | ❌ No | Copia descifrada en tu máquina. La leen Docker Compose y la API |

> Usamos siempre la versión `@dotenvx/dotenvx@2.38.2` y las opciones `--no-armor --no-native`: así la clave queda en el archivo `.env.keys` y no en servicios externos ni en el llavero del sistema, y funciona igual en Linux, macOS y Windows.

---

## Primera vez (cada integrante)

1. Pedir la **clave privada** a Jeffry. Se envía por **un enlace de un solo uso** (Bitwarden Send o similar), **nunca** pegada en un chat o grupo.
2. Crear el archivo `.env.keys` en la raíz del repositorio con esa línea:
   ```dotenv
   DOTENV_PRIVATE_KEY_EQUIPO="<clave recibida>"
   ```
3. Generar tu `.env` (ver la sección siguiente).

## Generar o actualizar tu `.env`

Ejecutarlo la primera vez y **después de cada `git pull` que cambie `.env.equipo`**:

```bash
# Linux, macOS, Git Bash
npx -y @dotenvx/dotenvx@2.38.2 decrypt -f .env.equipo --stdout --no-armor --no-native > .env
```

```powershell
# Windows: con ">" PowerShell escribe el archivo en UTF-16 y el .env no se lee.
# Usar Git Bash (comando de arriba), o desde PowerShell delegar la redirección a cmd:
cmd /c "npx -y @dotenvx/dotenvx@2.38.2 decrypt -f .env.equipo --stdout --no-armor --no-native > .env"
```

El `.env` queda en la **raíz** del repositorio. Docker Compose lo lee desde ahí, y la API también: `pydantic-settings` busca `../.env` cuando se ejecuta desde `backend/`.

**Alternativa sin crear `.env`:** inyectar las variables solo al ejecutar un comando:

```bash
npx -y @dotenvx/dotenvx@2.38.2 run -f .env.equipo --no-armor --no-native -- uv run uvicorn app.main:app --reload
```

## Cambiar o agregar una variable

**Nunca** editar `.env.equipo` a mano para un valor secreto: usar `set`, que lo cifra.

```bash
# secreto (se cifra)
npx -y @dotenvx/dotenvx@2.38.2 set DATABASE_URL "postgresql://..." -f .env.equipo --no-armor --no-native

# no secreto (queda en texto plano)
npx -y @dotenvx/dotenvx@2.38.2 set DB_POOL_MAX 8 -f .env.equipo --plain --no-armor --no-native
```

Después: regenerar tu `.env`, hacer commit de `.env.equipo` y **avisar en el grupo** para que los demás hagan `git pull` y regeneren el suyo.

Para leer un solo valor:

```bash
npx -y @dotenvx/dotenvx@2.38.2 get DATABASE_URL -f .env.equipo --no-armor --no-native
```

---

## En el VPS

El servidor no necesita el archivo `.env.keys`: basta la clave en una variable de entorno. Guía completa del despliegue (HTTPS con Caddy, datos, operación): [despliegue.md](despliegue.md).

```bash
export DOTENV_PRIVATE_KEY_EQUIPO="<clave>"     # o guardarla en el gestor de secretos del VPS
npx -y @dotenvx/dotenvx@2.38.2 decrypt -f .env.equipo --stdout --no-armor --no-native > .env
chmod 600 .env
docker compose up -d
```

---

## Seguridad

- **`.env.keys` y `.env` nunca se suben**: ya están en `.gitignore`. Antes de cada commit, revisar con `git status` que no aparezcan.
- **Respaldo de la clave:** Jeffry la guarda en un gestor de contraseñas. **Si se pierde, no hay forma de descifrar `.env.equipo`**: habría que volver a cargar todos los secretos.
- **Si la clave se filtra o alguien deja el equipo:**
  1. Cambiar la contraseña de la base de datos en Supabase (*Project Settings → Database*) y la API key del LLM.
  2. Generar una clave nueva y volver a cifrar: borrar `.env.keys` y `DOTENV_PUBLIC_KEY_EQUIPO` de `.env.equipo`, poner los valores nuevos y ejecutar `encrypt`.
  3. Repartir la clave nueva.
- La clave da acceso a **todos** los secretos del archivo: compartirla solo con quien trabaja en el backend.
