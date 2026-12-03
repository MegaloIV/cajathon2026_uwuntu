# cajathon2026_uwuntu

**Desafío NEG-01 · Equipo UWUNTU · Cajathon Caja Trujillo 2026**

> **Cuotas que resisten la temporada y el clima.** Cronogramas de pago a la medida del negocio, con un plan B pactado que se activa con el aviso oficial del ENFEN.

Este README explica **cómo vamos a trabajar el backend**. El documento completo de la propuesta está en [`Propuesta_NEG-01_UWUNTU.md`](Propuesta_NEG-01_UWUNTU.md) (versión Markdown del PDF).

---

## 1. Qué tiene que hacer el backend

El backend es el motor: recibe lo que el analista ingresa en la visita y devuelve **tres cronogramas** (fijo, flexible conservador y flexible con plan B), cada uno con su **probabilidad de atraso por escenario climático** y el **valor presente (VP) para la Caja**.

### Funcionalidad crítica (lo que **tiene** que funcionar en vivo)

> El analista ingresa **giro, zona, monto, plazo y la conversación** con el cliente. En **menos de un minuto** recibe tres cronogramas con la probabilidad de atraso de cada uno en cada escenario y el VP para la Caja.

Las bases (5.2) exigen al menos **3/5 en funcionalidad crítica** para optar a premio. Todo lo demás es secundario frente a esto.

### Reglas que no se negocian

- **El LLM no decide la cuota.** Solo convierte la conversación en un perfil y explica el resultado. La cuota la decide el optimizador.
- **No es un modelo supervisado de "mejor cuota"**: no hay datos con la respuesta correcta (casi todo se pagó con cuota fija). Usamos IA para pronosticar flujo y simular, y optimización para decidir.
- **VP para la Caja ≥ VP con cuota fija**, garantizado por construcción.
- **Siempre hay cuota mínima** (hábito de pago).
- **El plan B solo se activa con un disparador externo** (alerta ENFEN o emergencia en la zona), nunca a pedido del cliente.
- **Privacidad:** el agente no recibe nombres ni documentos. SUNAT solo se usa agregado por zona y rubro.
- **La exposición de una zona sirve para diseñar el cronograma, nunca para negar el crédito.**

---

## 2. Arquitectura

```text
           ┌─────────────────────── backend (API REST) ────────────────────────┐
Estado     │                                                                     │
ENFEN ───▶ │ escenarios ──▶ flujo (pronóstico) ──▶ simulación MC ──▶ optimizador │──▶ 3 cronogramas
           │    ▲                 ▲                                       │      │    + P(atraso) por escenario
           │    │                 │                                       ▼      │    + VP Caja
           │    │        perfil del cliente ◀── agente LLM ◀── conversación     │
           │    │        exposición zona/rubro (SUNAT + CENEPRED)        plan B │
           │    └──────── mismo aviso ENFEN durante el crédito ──────────────────┘
           └─────────────────────────────────────────────────────────────────────┘
                                         ▲
                     data/processed  (datos públicos ya descargados y limpios)
```

### Stack

| Componente | Herramienta | Licencia |
| --- | --- | --- |
| API | FastAPI + Uvicorn | MIT / BSD-3 |
| Datos | Python, pandas, DuckDB | BSD-3 / MIT |
| Modelo bayesiano | PyMC | Apache 2.0 |
| Optimizador | CVXPY (o SciPy / OR-Tools) | Apache 2.0 / BSD-3 |
| Agente conversacional | LLM comercial por API (proveedor configurable por variable de entorno) | Suscripción |

> ⚠️ La propuesta menciona **Streamlit** como interfaz. Como el repo separa `frontend/` y `backend/`, el backend expone una **API REST** y el frontend la consume. **FastAPI no está en la tabla de tecnología preexistente** (sección 8.3 de las bases): hay que agregarlo antes de la entrega.

---

## 3. Estructura del backend

```text
backend/
├── app/
│   ├── main.py                 # FastAPI: crea la app y monta los routers
│   ├── config.py               # settings (.env): rutas de datos, API key LLM, umbrales de la Caja
│   ├── api/                    # endpoints (solo validan y llaman a domain/)
│   │   ├── enfen.py
│   │   ├── catalogos.py
│   │   ├── perfil.py
│   │   ├── cronogramas.py
│   │   ├── cartera.py
│   │   └── exposicion.py
│   ├── schemas/                # modelos Pydantic de entrada/salida (contrato con frontend)
│   ├── domain/                 # lógica pura, sin FastAPI → testeable
│   │   ├── escenarios.py       # estado ENFEN → probabilidades de los 4 caminos
│   │   ├── temporada.py        # perfil estacional por giro (BCRP, MIDAGRI)
│   │   ├── flujo.py            # pronóstico del flujo por giro × zona (bayesiano jerárquico)
│   │   ├── simulacion.py       # Monte Carlo: ~1000 trayectorias por cliente y escenario
│   │   ├── optimizador.py      # cronograma con restricciones de probabilidad
│   │   ├── plan_b.py           # disparador y recuperación en meses fuertes
│   │   ├── metricas.py         # VP, P(atraso), costo total
│   │   ├── exposicion.py       # SUNAT × CENEPRED por zona y rubro proveedor
│   │   └── cartera.py          # backtest de toda la cartera sintética
│   └── agente/
│       ├── perfil.py           # conversación → perfil estructurado (JSON)
│       └── explicacion.py      # cronograma → explicación en lenguaje simple
├── data/
│   ├── raw/                    # descargas originales (no se versionan si pesan)
│   ├── processed/              # parquet/duckdb listos para el backend
│   └── fallback/               # estado ENFEN y respuestas guardadas si no hay internet
├── scripts/                    # ETL: un script por fuente (ver sección 5)
├── tests/
├── pyproject.toml
└── .env.example
```

**Regla:** `domain/` no importa nada de `api/` ni de FastAPI. Así cada pieza se prueba sola y se puede llamar desde un notebook.

---

## 4. Contrato de la API (para que frontend trabaje en paralelo)

Base: `/api/v1`. Mientras un endpoint no esté listo, devuelve un **mock con la misma forma**; el frontend nunca espera al backend.

| Método | Ruta | Qué hace |
| --- | --- | --- |
| `GET` | `/enfen/estado` | Estado vigente (`no_activo`, `vigilancia`, `alerta`), magnitud esperada, fuente y fecha |
| `PUT` | `/enfen/estado` | **Demo:** fuerza el estado para mostrar el recálculo en pantalla |
| `GET` | `/escenarios` | Probabilidades de `normal`, `lluvias_fuertes`, `nino_fuerte`, `nino_extraordinario` |
| `GET` | `/catalogos/giros` · `/catalogos/zonas` | Listas para los selectores |
| `POST` | `/perfil` | Conversación → perfil (meses fuertes, flojos, gastos fijos) |
| `POST` | `/cronogramas` | **Funcionalidad crítica.** Devuelve los 3 cronogramas |
| `POST` | `/cronogramas/explicacion` | Explicación en lenguaje simple para el cliente |
| `POST` | `/cartera/simulacion` | Cartera sintética: fijo vs flexible vs flexible + plan B |
| `GET` | `/exposicion` | GeoJSON por zona: % de cartera en zonas/rubros proveedores expuestos |
| `GET` | `/health` | Healthcheck |

### `POST /cronogramas`

```jsonc
// request
{
  "giro": "calzado",
  "zona": "el_porvenir",
  "monto": 15000,
  "plazo_meses": 12,
  "tea": 0.35,
  "perfil": {                       // salida de POST /perfil (o editado por el analista)
    "meses_fuertes": [3, 4, 11, 12],
    "meses_flojos": [1, 2, 6],
    "ingreso_mensual_tipico": 6000,
    "gastos_fijos": 2500
  }
}
```

```jsonc
// response
{
  "escenarios": { "normal": 0.15, "lluvias_fuertes": 0.25, "nino_fuerte": 0.35, "nino_extraordinario": 0.25 },
  "estado_enfen": "alerta",
  "cronogramas": [
    {
      "tipo": "fijo",                       // "fijo" | "flexible" | "flexible_plan_b"
      "cuotas": [{ "mes": "2027-01", "monto": 1480.2 }],
      "vp_caja": 15000.0,
      "costo_total_cliente": 17762.4,
      "p_atraso": { "normal": 0.04, "lluvias_fuertes": 0.11, "nino_fuerte": 0.27, "nino_extraordinario": 0.41 },
      "p_atraso_ponderada": 0.23,
      "plan_b": null                        // en flexible_plan_b: { "disparador": ..., "cuota_minima": ..., "meses_recuperacion": [...] }
    }
  ],
  "tiempo_calculo_ms": 2100
}
```

---

## 5. Datos

Todo se **descarga y procesa antes** de la demo; el backend solo lee `data/processed/`. Un script por fuente en `scripts/`:

| Script | Fuente | Salida | Prioridad |
| --- | --- | --- | --- |
| `sunat_padron.py` | Padrón reducido RUC (ya descargado 24/11/2026) | empresas activas por distrito × rubro | Alta |
| `bcrp_sectores.py` | BCRP síntesis La Libertad / BCRPData | índice mensual por sector → temporada por giro | Alta |
| `enfen_estado.py` | Comunicados ENFEN | estado vigente (+ copia en `data/fallback/`) | Alta |
| `icen.py` | ICEN (IGP) | serie histórica → probabilidades base de escenarios | Alta |
| `cenepred.py` | CENEPRED / SIGRID | susceptibilidad a inundación/huaico por zona | Media |
| `midagri_calendario.py` | MIDAGRI SIEA | calendario agrícola regional | Media |
| `pisco_lluvia.py` | SENAMHI PISCO (NetCDF) | lluvia por zona en años análogos 1998, 2017, 2023 | Media |
| `overture.py` | Overture Maps (18/11/2026) | negocios visibles donde SUNAT no llega | Baja |
| `enaho.py` | INEI ENAHO | ingresos de independientes por oficio (verificar muestra) | Baja |
| `cartera_sintetica.py` | Datos sintéticos de la Caja | clientes normalizados (giro, zona, historial) | **Bloqueante** |

> Si los datos sintéticos de la Caja **no traen giro y zona**, los generamos nosotros calibrados con estas fuentes y lo explicamos en la demo (pregunta 1 al PO).

---

## 6. Cómo funciona cada pieza

### 6.1 Escenarios (`domain/escenarios.py`)
- Probabilidades base de los 4 caminos calibradas con la historia del **ICEN**.
- Se ajustan según el estado vigente del **ENFEN** (tabla de ajuste por estado y magnitud esperada).
- Impacto por sector de cada escenario: años análogos (1998, 2017, 2023) en series BCRP + lluvia PISCO.
- Cambiar el estado ENFEN **recalcula todo**: es el punto 2 de la demo.

### 6.2 Flujo del negocio (`domain/flujo.py`, `domain/temporada.py`)
- Modelo **jerárquico bayesiano** por giro × zona: con poca info del cliente se apoya en el perfil del giro; con más info, se ajusta al cliente.
- Si el cliente no sabe describir sus meses → perfil del **rubro dominante en su zona** (SUNAT).
- Golpe del escenario = exposición de **su zona** + exposición de **su rubro proveedor** (ej.: zapatero de Alto Trujillo depende de curtiembres de El Porvenir).
- Empresas más nuevas (RUC más alto) → más dispersión.
- Salida: **distribución**, no un número.

### 6.3 Simulación (`domain/simulacion.py`)
- ~1000 trayectorias de ingreso mensual por cliente y escenario (vectorizado con NumPy).
- Excedente = ingreso − gastos fijos.

### 6.4 Optimizador (`domain/optimizador.py`)
Variables: cuota `c_t` de cada mes. Restricciones:

| Regla | Formulación |
| --- | --- |
| Caja no pierde valor | `VP(c) ≥ VP(cuota fija)` |
| Cuota pagable en todos los caminos | `P(c_t > excedente_t) ≤ ε` (ε lo fija la Caja). Con muestras: `c_t ≤ cuantil_ε(excedente_t)` → queda **lineal** |
| Cuota ≤ % del excedente proyectado | `c_t ≤ α · E[excedente_t]` |
| Hábito de pago | `c_t ≥ c_min` |
| Costo acotado | `Σ c_t ≤ (1 + tope) · Σ cuota_fija` |

Objetivo sugerido: minimizar P(atraso) ponderada (o maximizar holgura mínima). Si el problema es infactible, se relaja ε y se informa al analista. Debe resolver en **segundos**.

Tres salidas: **fijo** (francés), **flexible conservador** (optimizador sin plan B), **flexible + plan B**.

### 6.5 Plan B (`domain/plan_b.py`)
- Disparador: ENFEN en **alerta** **o** zona en **estado de emergencia** (se combina con lluvia local PISCO para no depender solo del aviso nacional).
- Durante los meses activos: cuota = `c_min`.
- La diferencia se recupera en los **meses fuertes del giro**, manteniendo `VP ≥ VP fijo`.
- No aumenta el monto prestado ni abre crédito nuevo.

### 6.6 Agente LLM (`agente/`)
- `perfil.py`: conversación → JSON validado con Pydantic (`meses_fuertes`, `meses_flojos`, `ingreso_mensual_tipico`, `gastos_fijos`). Antes de enviar, **se eliminan nombres/documentos**.
- `explicacion.py`: recibe el cronograma elegido y lo explica en lenguaje simple.
- Si no hay internet o falla la API → formulario manual del perfil y explicación por plantilla. La demo no depende del LLM.

### 6.7 Cartera y exposición (`domain/cartera.py`, `domain/exposicion.py`)
- Misma cartera sintética con fijo / flexible / flexible + plan B → % en atraso en escenario Niño y VP para la Caja.
- Mapa: qué parte de la cartera depende de zonas y rubros proveedores en peligro de inundación.

---

## 7. Plan de trabajo (por prioridad)

Trabajamos en este orden. **No se pasa a la siguiente fase sin que la anterior funcione de punta a punta.**

### Fase 0 — Esqueleto (primeras horas)
- [ ] `pyproject.toml`, FastAPI con `/health` y todos los endpoints devolviendo **mocks** con el contrato de la sección 4.
- [ ] Frontend ya puede consumir.

### Fase 1 — Funcionalidad crítica mínima ✅ (meta: 3/5 asegurado)
- [ ] Perfiles de temporada **simples** por giro (BCRP).
- [ ] Escenarios con tabla fija por estado ENFEN.
- [ ] Simulación Monte Carlo + optimizador lineal (cuantiles).
- [ ] `POST /cronogramas` real con los 3 cronogramas, P(atraso) y VP.
- [ ] `PUT /enfen/estado` recalcula.

### Fase 2 — Demo completa
- [ ] Plan B con disparador y recuperación.
- [ ] `POST /perfil` y explicación con LLM (+ fallback).
- [ ] Cartera sintética: comparación fijo / flexible / plan B.
- [ ] Exposición SUNAT × CENEPRED (GeoJSON).
- [ ] Caso de demo: **taller de calzado en El Porvenir** listo y probado.

### Fase 3 — Mejoras si sobra tiempo
- [ ] Modelo jerárquico bayesiano (PyMC) en lugar de perfiles simples.
- [ ] Calibración con años análogos (PISCO, ICEN).
- [ ] Contagio por rubro proveedor.

### Plan de contingencia (de la propuesta, sección 8)
Si el tiempo no alcanza: **perfiles de temporada simples por giro y 3 escenarios en lugar de 4**. La funcionalidad crítica sigue igual.

---

## 8. Cómo levantar el backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env              # completar API key del LLM y rutas
python scripts/<fuente>.py        # generar data/processed/ (solo la primera vez)
uvicorn app.main:app --reload     # http://localhost:8000/docs
pytest
```

Variables de entorno principales (`.env.example`):

```dotenv
LLM_API_KEY=
LLM_MODEL=
DATA_DIR=./data/processed
OFFLINE_MODE=false        # true → usa data/fallback y desactiva el LLM
EPSILON_ATRASO=0.10       # umbral de probabilidad de atraso por mes
ALFA_EXCEDENTE=0.60       # cuota máxima como % del excedente proyectado
TOPE_COSTO_TOTAL=0.05     # costo extra máximo para el cliente vs cuota fija
```

> Los valores de `EPSILON_ATRASO`, `ALFA_EXCEDENTE` y `TOPE_COSTO_TOTAL` son **supuestos** hasta que la Caja los defina.

---

## 9. Convenciones del equipo

- **Ramas:** `main` siempre funcional para la demo. Trabajo en `feat/<pieza>` (ej. `feat/optimizador`) y PR corto a `main`.
- **Commits:** en español, imperativo: `agrega restricción de VP al optimizador`.
- **Contrato primero:** cualquier cambio en `schemas/` se avisa al frontend antes de hacer merge.
- **Tests mínimos obligatorios** en `domain/`: el optimizador siempre cumple `VP ≥ VP fijo` y `c_t ≥ c_min`; el plan B solo se activa con disparador.
- **Tiempos:** `POST /cronogramas` < 60 s (objetivo < 5 s). Medir y devolver `tiempo_calculo_ms`.
- **No versionar** datos pesados, `.env` ni API keys.

---

## 10. Dependencias y preguntas abiertas al product owner

Cada respuesta cambia lo que construimos. Mientras no lleguen, trabajamos con el **supuesto** indicado:

| # | Pregunta | Supuesto mientras tanto |
| --- | --- | --- |
| 1 | ¿Los datos sintéticos traen **giro y zona** de cada cliente + historial de pagos mes a mes? | Los generamos nosotros con las fuentes públicas |
| 2 | ¿El ajuste pactado se trata como **condición original** o como **reprogramación**? | Condición original; el backend no modela provisiones |
| 3 | ¿Qué **indicador** define que un cronograma es mejor: mora a 30 días, pérdida esperada, VP o retención? | P(atraso) ponderada por escenario + VP; el objetivo del optimizador es configurable |

Otras dependencias:
- Internet en el hub para ENFEN y LLM → hay **respaldo con datos guardados** (`OFFLINE_MODE`).

### Fuera de alcance
- Integración con los sistemas de la Caja.
- Redacción legal de la cláusula del plan B.
- Validación con clientes reales (siguiente paso: piloto).
