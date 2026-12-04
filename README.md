# cajathon2026_uwuntu

**Desafío NEG-01 · Equipo UWUNTU · Cajathon Caja Trujillo 2026**

> **Cuotas que resisten la temporada y el clima.** Cronogramas de pago a la medida del negocio, con un plan B de reserva que se habilita con el aviso oficial del ENFEN y que el cliente decide si acepta.

Este README explica **cómo vamos a trabajar el backend**. El documento completo de la propuesta está en [`Propuesta_NEG-01_UWUNTU.md`](Propuesta_NEG-01_UWUNTU.md) (versión Markdown del PDF).

> **Actualizado tras la entrevista con el mentor:** el Niño ya no baja las cuotas del cronograma base, se agrega el período de gracia, la alerta temprana y la vista de planificación regional. Detalle y motivos en [`docs/entrevista-mentor.md`](docs/entrevista-mentor.md).

> **Actualizado tras la entrevista sobre el ciclo del negocio:** lo que evalúa el asesor es un punto del ciclo del cliente, no su promedio; el cronograma tiene que ubicarlo en su ciclo y moverse con él, y la herramienta tiene que darle al asesor el sustento para el comité de créditos. Detalle, decisiones y preguntas abiertas en [`docs/entrevista-ciclo-negocio.md`](docs/entrevista-ciclo-negocio.md).

---

## 1. Qué tiene que hacer el backend

El backend es el motor: recibe lo que el analista ingresa en la visita y devuelve **tres cronogramas** (fijo, estacional y estacional con plan B), cada uno con su **probabilidad de atraso por escenario climático** y el **valor presente (VP) para la Caja**, más una **alerta temprana** si la zona tiene alto riesgo climático durante el plazo.

Sirve para **cualquier negocio, formal o informal**: el giro y la zona los declara el asesor, y los datos de SUNAT solo dan contexto agregado por zona y rubro.

### Funcionalidad crítica (lo que **tiene** que funcionar en vivo)

> El analista ingresa **giro, zona, monto, plazo y la conversación** con el cliente. En **menos de un minuto** recibe tres cronogramas con la probabilidad de atraso de cada uno en cada escenario, el VP para la Caja y, si corresponde, la alerta temprana de su zona.

Las bases (5.2) exigen al menos **3/5 en funcionalidad crítica** para optar a premio. Todo lo demás es secundario frente a esto.

### Reglas que no se negocian

- **El LLM no decide la cuota.** Solo convierte la conversación en un perfil y explica el resultado. La cuota la decide el optimizador.
- **No es un modelo supervisado de "mejor cuota"**: no hay datos con la respuesta correcta (casi todo se pagó con cuota fija). Usamos IA para pronosticar flujo y simular, y optimización para decidir.
- **VP para la Caja ≥ VP con cuota fija**, garantizado por construcción.
- **Siempre hay cuota mínima** (hábito de pago), salvo en un **período de gracia** justificado por el ciclo productivo.
- **Factores internos en el cronograma, factores externos en el plan B.** La temporada del giro, el ciclo productivo y los ingresos del hogar se planifican en el cronograma base. El Niño y las lluvias **no bajan las cuotas por adelantado**: si el Niño no llega, el cliente pagaría poco teniendo liquidez y ese dinero se desvía.
- **El plan B se ofrece, nunca se impone.** Solo se habilita con un disparador externo (alerta ENFEN o emergencia en la zona) y **solo en zonas con alta probabilidad de impacto**. Entonces el asesor le envía la simulación al cliente, y se aplica **solo si el cliente la acepta** y el asesor la confirma tras revisar que no haya sobreendeudamiento ([entrevista con el experto](docs/entrevista-experto-financiero.md): las reprogramaciones de oficio de la pandemia generaron quejas).
- **Cuota de 30 % a 40 % del saldo neto** del hogar (ingresos − gastos del negocio y del hogar − cuotas de otros créditos), como se evalúa hoy. El factor depende del producto: en la [entrevista sobre el ciclo del negocio](docs/entrevista-ciclo-negocio.md) el ejemplo fue 0.7 del disponible, así que el valor y su base quedan por confirmar con la Caja (`SURPLUS_ALPHA` = 0.40).
- **El cronograma sigue el ciclo del negocio desde donde está el cliente hoy.** El giro, la zona y la actividad principal de la zona dan la **forma** del ciclo; la evaluación del asesor da el **nivel** del cliente. Paga más en la cima y menos en el valle, y devuelve el crédito lo antes posible sin ahogarse.
- **Capacidad de pago del hogar**: se considera el ingreso de la unidad familiar (por ejemplo, el negocio del cónyuge), no solo el del titular.
- **No se exige RUC**: la mayoría de microempresarios es informal.
- **Privacidad:** el agente no recibe nombres ni documentos. SUNAT solo se usa agregado por zona y rubro.
- **La exposición de una zona sirve para diseñar el crédito (plazo y cronograma), nunca para negarlo.**
- **No reemplaza la evaluación del asesor:** cubre la parte cuantitativa (flujo del hogar) y parte de la cualitativa. El récord en las centrales de riesgo lo sigue revisando el asesor.
- **Quién la usa:** el **asesor** en la prospección, la evaluación y la propuesta; el **comité de créditos** para aprobar un cronograma no uniforme con su sustento; y los **gerentes** para la planificación por zona. El cliente no usa la herramienta: lo evalúa el asesor.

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
│   │   ├── catalogs.py
│   │   ├── profile.py
│   │   ├── schedules.py
│   │   ├── portfolio.py
│   │   ├── planning.py
│   │   └── exposure.py
│   ├── schemas/                # modelos Pydantic de entrada/salida (contrato con frontend)
│   ├── domain/                 # lógica pura, sin FastAPI → testeable
│   │   ├── scenarios.py       # estado ENFEN → probabilidades de los 4 caminos
│   │   ├── season.py        # perfil estacional por giro (BCRP, MIDAGRI)
│   │   ├── cash_flow.py            # pronóstico del flujo por giro × zona (bayesiano jerárquico)
│   │   ├── simulation.py       # Monte Carlo: ~1000 trayectorias por cliente y escenario
│   │   ├── optimizer.py      # cronograma con restricciones de probabilidad
│   │   ├── gracia.py           # período de gracia total o parcial por ciclo productivo
│   │   ├── plan_b.py           # disparador por zona y recuperación en meses fuertes
│   │   ├── alerta.py           # alerta temprana: plazo recomendado antes de la temporada de riesgo
│   │   ├── metrics.py         # VP, P(atraso), presión de pago, costo total
│   │   ├── exposure.py       # SUNAT × CENEPRED por zona y rubro proveedor
│   │   ├── portfolio.py          # backtest de toda la cartera sintética
│   │   └── planning.py    # riesgo por zona × mes para gerentes regionales
│   └── agent/
│       ├── profile.py           # conversación → perfil estructurado (JSON)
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

> **Frontend:** los cambios del contrato, con lo que hay que hacer en cada uno, se anotan en [`docs/avisos-frontend.md`](docs/avisos-frontend.md). Leerlo después de cada `git pull`.

**Sesión:** todo `/api/v1` pide `Authorization: Bearer <access_token>` de Supabase Auth (`supabase.auth.getSession()` en el frontend). Sin token o con uno vencido, **401**; con un rol sin acceso, **403**. El rol sale de `public.perfiles`:

| Rol | Acceso |
| --- | --- |
| `asesor` | Evaluar clientes, reprogramar y el plan B solo de **sus** evaluaciones (las ajenas responden 404). Todo usuario nuevo entra como asesor |
| `gerente` (de negocios o regional) | Además: `GET /planning/zones`, `GET /planning/collection`, `POST /portfolio/simulation`, `PUT /enfen/status`, `GET /evaluations/advisors` y las evaluaciones de todos (con el nombre de cada asesor y su filtro) |
| `gerente` con `region` (gerente regional) | Lo mismo, pero limitado a su región: `GET /evaluations`, `GET /planning/zones`, `GET /planning/collection`, `POST /portfolio/simulation` y `GET /exposure` muestran solo las zonas de esa región; las evaluaciones de otra región responden 404 |

El rol y la región (`perfiles.region`: null = todas las regiones; con valor, uno de `zones.region`) solo se cambian en Supabase (panel o SQL); nadie puede cambiar los suyos desde la app.

Cada evaluación guarda al asesor (`advisor_id`) y el historial del plan B, quién hizo cada cambio (`changed_by`). `/health` y `/docs` no piden sesión. Solo en local se puede apagar con `AUTH_REQUIRED=false`.

| Método | Ruta | Qué hace |
| --- | --- | --- |
| `GET` | `/enfen/status` | Estado vigente (`inactive`, `watch`, `alert`), magnitud esperada, fuente y fecha |
| `PUT` | `/enfen/status` | **Demo:** fuerza el estado para mostrar el recálculo en pantalla |
| `GET` | `/scenarios` | Probabilidades de `normal`, `heavy_rains`, `strong_nino`, `extreme_nino` |
| `GET` | `/catalogs/business-types` · `/catalogs/zones` | Listas para los selectores (padrón SUNAT procesado; sin él, las de demostración) |
| `POST` | `/profile` | Conversación → perfil (meses fuertes, flojos, meses sin ingreso, gastos fijos, otros ingresos del hogar, cuotas de otros créditos), notas del asistente en `notices[1:]` y, si la conversación los dice, el préstamo que pidió el cliente (`loan_request`: monto, plazo, TEA, primera cuota; solo copiados, nunca sugeridos), lo que declaró de sus deudas (`credit_bureau`, a confirmar en la central) y el giro del catálogo (`business_type`). Sin LLM, perfil de ejemplo (`origin: "demo"`); si el LLM falla o tarda, **503** para mostrar el formulario manual |
| `POST` | `/schedules` | **Funcionalidad crítica.** Devuelve los 3 cronogramas y `cycle`: en qué parte de su ciclo está el negocio hoy (creciente, cima, declive, valle) y los próximos 12 meses |
| `POST` | `/schedules/committee-report` | **Sustento para el comité de créditos** del cronograma que propone el asesor (`chosen_schedule`), con el mismo cuerpo de `/schedules`: perfil y fuentes, fase del ciclo, cuota máxima por mes y comparación con la cuota fija. El LLM solo redacta con las cifras del motor; sin LLM, plantilla (`origin`). Nunca falla por el LLM |
| `POST` | `/schedules/explanation` | Explicación en lenguaje simple (prioridad baja: el mentor indicó que el cliente no necesita ver el detalle). Con LLM `origin: "llm"`; sin LLM o si falla, plantilla (`origin: "template"`). Nunca falla por el LLM |
| `POST` | `/schedules/committee-report/stream` · `/schedules/explanation/stream` | Lo mismo que los dos anteriores, con el mismo cuerpo y los mismos roles, pero a medida que el LLM escribe (`text/event-stream`): `facts` (solo el sustento: las cifras, primero), `delta` (un trozo más), `replace` (la plantilla reemplaza lo recibido: sin LLM, si falla o si presenta el plan B como automático) y `done` (`text`, `origin`). Los errores (401, 422) llegan como JSON antes del stream. El sustento comparte la caché con el endpoint sin streaming |
| `GET` | `/evaluations` | Historial de evaluaciones, de la más reciente a la más antigua (`limit`, `offset`; filtros `zone_id`, `business_type_id` y, solo gerentes, `advisor_id`): fecha, asesor (`advisor_name`, `advisor_agency` de `perfiles`; null sin nombre), giro, zona, monto, plazo, probabilidad de atraso del cronograma recomendado y estado del plan B. Asesor: las suyas; gerente: todas; gerente regional: su región. Sin base → 503 |
| `GET` | `/evaluations/advisors` | Solo gerentes: asesores con evaluaciones a su vista (nombre, agencia y cuántas), para el filtro del historial. Asesor → 403 |
| `GET` | `/evaluations/{evaluation_id}` | Detalle: la solicitud y la respuesta de `POST /schedules` guardadas, para volver a ver los cronogramas y seguir el plan B. Ajena → 404 |
| `GET` | `/evaluations/{evaluation_id}/plan-b` | Estado del plan B de una evaluación (`not_offered`, `offered`, `accepted`, `rejected`, `confirmed`), acciones posibles e historial |
| `POST` | `/evaluations/{evaluation_id}/plan-b` | Registra `offer` (el asesor envía la simulación), `accept`/`reject` (decide el cliente), `confirm` (el asesor, tras revisar sobreendeudamiento) o `revert` (el cliente ya no quiere el plan B confirmado y vuelve el cronograma original). Transición inválida → 409; evaluación no guardada → 404; sin base → 503 |
| `POST` | `/restructuring/simulation` | Créditos que ya existen: compara reprogramar (`reschedule`) y refinanciar (`refinance`), para el cliente y para la Caja. Solo simula |
| `POST` | `/restructuring/evaluation` | Nueva evaluación de un cliente que pide reprogramar: la cuota pagable sale del flujo de caja (perfil) y se comparan las opciones. No guarda nada |
| `GET` · `POST` | `/restructuring/requests` | Solicitudes de reprogramación (con `advisor_name` y `advisor_agency` del asesor): lista reciente (asesor: las suyas; gerente: todas; gerente regional: las de zonas de su región) y alta con la opción elegida. Exige `client_requested: true` y `zone_id` del catálogo (si no, 422). Sin base → 503 |
| `GET` | `/restructuring/requests/{request_id}` | Detalle: zona, evaluación, opción elegida, acciones posibles, historial y contrato nuevo. Ajena (o de otra región, para el gerente regional) → 404 |
| `POST` | `/restructuring/requests/{request_id}/status` | `offer`, `accept`/`reject`, `confirm` (exige `overindebtedness_checked: true` y emite el contrato nuevo). Transición inválida → 409 |
| `POST` | `/portfolio/simulation` | Cartera sintética: fijo vs estacional vs estacional + plan B (atraso, refinanciaciones evitadas y VP) |
| `GET` | `/planning/zones` | **Gerentes regionales:** riesgo climático por zona × mes, cartera expuesta y ajuste sugerido de metas de colocación y de cobranza. Considera las campañas comerciales (`campaign`, `target_reason`) y da la meta en soles (`suggested_lending_target`). Acepta `start`, `months` y `zone` |
| `GET` | `/planning/collection` | **Gerentes:** créditos de una zona (`zone_id`) con cuota en un mes (`month`), priorizados para cobranza, con la acción sugerida (llamar, visitar, ofrecer plan B) y el id del crédito en la cartera (`loan_id`). Sin nombres, DNI ni RUC |
| `GET` | `/exposure` | GeoJSON por zona: % de cartera en zonas/rubros proveedores expuestos |
| `GET` | `/health` | Healthcheck |

### `POST /schedules`

```jsonc
// request
{
  "business_type": "cultivo_palta",     // cualquier giro del catálogo
  "zone": "chao",                       // cualquier zona del catálogo
  "amount": 15000,
  "term_months": 12,
  "annual_rate": 0.35,                  // TEA en decimales
  "start_month": "2027-01",
  "profile": {                          // salida de POST /profile (o editado por el analista)
    "strong_months": [7, 8, 9],
    "weak_months": [3, 4],
    "no_income_months": [1, 2, 3, 4, 5, 6],   // ciclo productivo: sin ingreso del negocio
    "typical_monthly_income": 6000,
    "fixed_expenses": 2500,
    "other_household_income": 900,      // p. ej. bodega del cónyuge
    "other_debt_payments": 300          // cuotas de créditos en otras entidades (opcional, 0 por defecto)
  },
  // opcional: récord en las centrales de riesgo (solo la calificación SBS agregada)
  "credit_bureau": { "sbs_rating": "cpp", "has_overdue_debts": false },   // normal | cpp | deficient | doubtful | loss
  // opcional: evaluación cualitativa; baja el ingreso de esos meses antes de simular (hasta 10)
  "expected_events": [
    { "description": "Obra de la pista frente al negocio", "start_month": "2027-07", "duration_months": 2, "income_change_percent": -30 }
  ]
}
```

```jsonc
// response
{
  "scenarios": { "normal": 0.15, "heavy_rains": 0.25, "strong_nino": 0.35, "extreme_nino": 0.25 },
  "enfen_status": "alert",                // "inactive" | "watch" | "alert"
  "early_warning": {                      // null si la zona no tiene riesgo alto ni el récord lo sube
    "level": "high",                      // "low" | "medium" | "high"
    "risk_months": ["2027-01", "2027-02", "2027-03"],
    "max_recommended_term": 6,            // para terminar de pagar antes de la temporada de lluvias
    "recommendation": "Capital de trabajo a 6 meses; préstamo pequeño durante las lluvias y el normal después.",
    "reasons": ["Temporada de lluvias con riesgo en la zona: enero, febrero y marzo de 2027."]   // + la del récord (CPP o peor sube el nivel)
  },
  "summary": {                            // vista simple del asesor
    "light": "amber",                     // "green" | "amber" | "red"
    "decision": "grant_with_care",        // "grant" | "grant_with_care" | "refer_to_committee" (dudoso/pérdida)
    "recommendation": "Otorgar con cuidado el cronograma estacional. ...",
    "recommended_schedule": "seasonal",   // seasonal_plan_b si hay plan B que ofrecer
    "min_installment": 480.0, "max_installment": 2100.0,
    "reasons": ["..."]
  },
  "schedules": [
    {
      "kind": "fixed",                      // "fixed" | "seasonal" | "seasonal_plan_b"
      "installments": [{ "month": "2027-01", "amount": 1480.2, "interest_only": false }],
      "grace_period": null,                 // { "kind": "full" | "partial", "months": ["2027-01", ...] }
      "lender_pv": 15000.0,                 // VP para la Caja
      "client_total_cost": 17762.4,
      "p_late": { "normal": 0.04, "heavy_rains": 0.11, "strong_nino": 0.27, "extreme_nino": 0.41 },
      "p_late_weighted": 0.23,
      "p_payment_pressure": { "normal": 0.14, "heavy_rains": 0.20, "strong_nino": 0.29, "extreme_nino": 0.35 },
      "p_payment_pressure_weighted": 0.21,
      "plan_b": null,                       // en seasonal_plan_b, la oferta: { "trigger", "zone", "activatable_months", "minimum_installment", "recovery_months", "installments_if_accepted": [{ "month", "amount" }] }
      "recovery_time_months": 6,            // mes en que la Caja recupera la mitad en VP (punto medio del experto); null si no lo alcanza
      "light": "amber"                      // semáforo solo por p_late_weighted con POLICY_AMBER_P_LATE / POLICY_RED_P_LATE (rojo = atraso alto)
    }
  ],
  "notices": ["Datos de demostración: ..."],   // avisos en español para mostrar al asesor
  "compute_time_ms": 2100
}
```

---

## 5. Datos

Todo se **descarga y procesa antes** de la demo; el backend solo lee `data/processed/`. Un script por fuente en `scripts/`:

| Script | Fuente | Salida | Estado |
| --- | --- | --- | --- |
| `districts.py` | Límites distritales (HDX COD-AB con datos del IGN; OpenStreetMap para Alto Trujillo) | polígonos y centroides de las 84 zonas | Hecho |
| `sunat_registry.py` | Padrón reducido RUC (descargado el 03/12/2026) | empresas activas por distrito × rubro; catálogo de 27 giros | Hecho |
| `bcrp_sectors.py` | BCRPData, series sectoriales | índice mensual por sector → temporada por giro | Hecho |
| `enfen_bulletins.py` | Comunicados oficiales ENFEN | estado vigente (+ copia en `data/fallback/`) y ajuste de probabilidades | Hecho |
| `icen.py` | ICEN (IGP) | escenario de cada verano → probabilidades base | Hecho |
| `shock_analogs.py` | BCRP en los años análogos 1998, 2017 y 2023 | caída del ingreso por sector y escenario | Hecho |
| `cenepred.py` | CENEPRED / SIGRID (escenario de riesgo FEN) + Overture Maps | exposición de cada zona según dónde están sus negocios | Hecho |
| `zone_rainfall.py` | CHIRPS v3.0 (UCSB, 0.05°) | climatología 1991–2020 y lluvia de 1998, 2017 y 2023 por zona. Reemplaza a PISCO, que ahora pide login | Hecho |
| `zone_rainfall_current.py` | CHIRPS v3.0 final y preliminar (UCSB) | lluvia de la temporada en curso por zona frente a lo normal y señal de "impacto confirmado por lluvia" (informativa) | Hecho, mensual |
| `zone_monthly_risk.py` | Exposición × forma de la temporada de lluvias (CHIRPS; NASA POWER si falta) | riesgo por zona × mes | Hecho |
| `supplier_links.py` | Tabla manual giro → proveedor + SUNAT + exposición | contagio por rubro proveedor | Hecho (el motor lo usa en `drop_by_scenario`) |
| `synthetic_portfolio.py` | Catálogo real + informalidad de ComexPerú (ENAHO 2024) | cartera sintética de 600 créditos | Hecho |
| `load_catalogs.py`, `load_portfolio.py` | Las salidas anteriores | catálogos, exposición y cartera en Supabase | Hecho |
| `export_fallback.py` | `data/processed/` | copia JSON versionada en `data/fallback/` (regla 9) | Hecho |
| — | MIDAGRI SIEA, INEI ENAHO por oficio | calendario agrícola e ingresos por oficio | No se hizo: el agricultor declara su ciclo y el giro da la temporada |

> Los datos sintéticos de la Caja no llegaron, así que la cartera se genera con estas fuentes y se explica en la demo (pregunta 1 al PO). Detalle de cada fuente y sus supuestos: [`docs/backend/fuentes-datos-etl.md`](docs/backend/fuentes-datos-etl.md).

---

## 6. Cómo funciona cada pieza

### 6.1 Escenarios (`domain/scenarios.py`)
- Probabilidades base de los 4 caminos calibradas con la historia del **ICEN**.
- Se ajustan según el estado vigente del **ENFEN** (tabla de ajuste por estado y magnitud esperada).
- Impacto por sector de cada escenario: años análogos (1998, 2017, 2023) en series BCRP; la lluvia de esos años por zona sale de CHIRPS.
- Cambiar el estado ENFEN **recalcula todo**: es el punto 2 de la demo.

### 6.2 Flujo del negocio (`domain/cash_flow.py`, `domain/season.py`)
- Modelo **jerárquico bayesiano** por giro × zona: con poca info del cliente se apoya en el perfil del giro; con más info, se ajusta al cliente.
- Si el cliente no sabe describir sus meses → perfil del **rubro dominante en su zona** (SUNAT).
- **Ingreso del hogar** = ingreso del negocio + otros ingresos del hogar (cónyuge u otro negocio). Los **meses sin ingreso** del ciclo productivo (por ejemplo, de la siembra a la cosecha) tienen ingreso del negocio cero.
- Golpe del escenario = exposición de **su zona** + exposición de **su rubro proveedor** (ej.: zapatero de Alto Trujillo depende de curtiembres de El Porvenir).
- Empresas más nuevas (RUC más alto) → más dispersión.
- Salida: **distribución**, no un número.

### 6.3 Simulación (`domain/simulation.py`)
- ~1000 trayectorias de ingreso mensual por cliente y escenario (vectorizado con NumPy).
- Excedente (saldo neto) = ingreso del negocio + otros ingresos del hogar − gastos fijos − **cuotas de otros créditos** (`other_debt_payments`).

### 6.4 Optimizador (`domain/optimizer.py`)
**El cronograma base (estacional) se optimiza en el escenario normal**: con la temporada del giro, el ciclo productivo y los ingresos del hogar. El Niño no entra aquí; entra en el plan B (6.5). La P(atraso) de cada escenario climático se calcula después para mostrarla.

P(atraso) es la proporción de trayectorias con caja acumulada `Σ(excedente − cuota) < −1e-9` en algún mes con cuota positiva, sin ahorro inicial: el ahorro de los meses buenos paga los flojos. La gracia total no cuenta como atraso, pero su déficit se arrastra. Esta métrica es distinta de la restricción mensual del optimizador que se describe abajo.

**Presión de pago** (`p_payment_pressure`, por escenario, y `p_payment_pressure_weighted`): proporción de trayectorias en que, en algún mes con cuota positiva, la cuota supera el excedente **de ese mes**, sin ahorro previo. Mide el riesgo de tener que "ruletear" (pedir prestado en otra entidad para pagar un mes flojo), que `p_late` no ve si el hogar no guarda. Se muestra junto a P(atraso). El plan B se ofrece si baja la presión de pago en Niño fuerte; su `p_late` puede subir y se muestra al lado.

Variables: cuota `c_t` de cada mes. Restricciones:

| Regla | Formulación |
| --- | --- |
| Caja no pierde valor | `VP(c) ≥ VP(cuota fija)` |
| Cuota pagable | `P(c_t > excedente_t) ≤ ε` en el escenario normal (ε lo fija la Caja). Con muestras: `c_t ≤ cuantil_ε(excedente_t)` → queda **lineal** |
| Cuota ≤ % del excedente proyectado | `c_t ≤ α · E[excedente_t]`; α = **0.40** (30–40 % del saldo neto, según el experto) |
| **Cuota acorde a la capacidad** | `c_t ≥ β · E[excedente_t]` en meses con ingreso: no dejar liquidez ociosa que se desvíe |
| Hábito de pago | `c_t ≥ c_min`, salvo en el período de gracia |
| Período de gracia | **total**: `c_t = 0`; **parcial**: `c_t = intereses del mes`, en los meses sin ingreso del ciclo productivo. Parcial si los otros ingresos del hogar cubren los intereses |
| Costo acotado | `Σ c_t ≤ (1 + tope) · Σ fixed_installment` |

Objetivo sugerido: minimizar P(atraso) ponderada (o maximizar holgura mínima). Si el problema es infactible, se relaja ε y se informa al analista. Debe resolver en **segundos**.

Tres salidas: **fijo** (francés), **estacional** (optimizador, sin plan B) y **estacional + plan B**.

### 6.5 Plan B (`domain/plan_b.py`)
- Es un plan **de reserva, pactado desde el inicio**: el cronograma no cambia mientras no haya disparador.
- **El disparador lo habilita; el cliente decide.** Con el disparador, el asesor le envía la simulación del plan B; se aplica solo si el cliente la acepta y el asesor la confirma después de revisar que no tenga créditos nuevos en otras entidades (sobreendeudamiento). El motor no activa nada solo.
- **Solo para zonas con alta probabilidad de impacto** (`ZONE_ALERT_THRESHOLD`): el Niño no afecta a todo el país por igual.
- Disparador: ENFEN en **alerta** **o** zona en **estado de emergencia** (se puede combinar con la lluvia local de CHIRPS para no depender solo del aviso nacional: propuesta en [fuentes-datos-etl.md §2.5](docs/backend/fuentes-datos-etl.md)).
- Meses activables: la **temporada de lluvias** (en el norte, de noviembre a marzo o abril).
- Durante los meses activos: cuota = `c_min`.
- La diferencia se recupera en los **meses fuertes del giro**, manteniendo `VP ≥ VP fijo`.
- No aumenta el monto prestado ni abre crédito nuevo.

### 6.9 Reprogramación y refinanciamiento (`domain/restructuring.py`, `POST /restructuring/simulation`)
Para créditos que **ya existen**, cuando el golpe ya llegó ([entrevista con el experto](docs/entrevista-experto-financiero.md)). Motor y endpoint hechos.
- **Reprogramación (`reschedule`):** saldo de capital + TEA + la cuota que el cliente puede pagar según la nueva evaluación → plazo nuevo. No aplica si la capacidad es cero.
- **Refinanciamiento (`refinance`):** toda la deuda como crédito nuevo, con período de gracia de hasta 3 meses.
- Compara para los dos lados: cuota y costo total (cliente), VP y tiempo de recuperación (Caja). Siempre a pedido o con la aceptación del cliente.
- **Solicitudes (`/restructuring/requests`, `db/restructuring.py`):** solo si el cliente lo pide (`client_requested`). Nueva evaluación con el flujo de caja completo (`repayment_capacity`: `SURPLUS_ALPHA` × saldo neto promedio del año), estados `requested → offered → accepted | rejected → confirmed` con historial, y al confirmar (central de riesgos revisada) el contrato nuevo.

### 6.6 Agente LLM (`agent/`)
- `anonymize.py`: antes de cualquier llamada se reemplazan nombres (detectados por contexto: "me llamo", "señora", "mi esposo", "Rosa:"…, y en apuntes rápidos la palabra que abre una frase antes de un verbo como "gana" o "vende": "steven gana 4000"; luego se borran todas sus apariciones, con o sin mayúscula), DNI (8 dígitos), RUC (11 dígitos que empiezan con 10/15/17/20), teléfonos y correos por marcas (`[nombre]`, `[DNI]`…). El LLM nunca recibe datos personales.
- `llm.py`: el cliente se crea una vez al arrancar (`app.state.llm`): el SDK `anthropic` con claves `sk-ant-…` o la API compatible con OpenAI (Devlum) con `sk-dl-…` (`LLM_PROVIDER`, `LLM_BASE_URL`), con timeout de 45 s (`LLM_TIMEOUT_SECONDS`) y sin reintentos. Sin `LLM_API_KEY` o con `OFFLINE_MODE=true` no hay cliente y la API usa sus respaldos. Activa el respaldo del servidor (`fallbacks="default"`) por si el modelo declina.
- `profile.py`: conversación → `ClientProfileModel` (meses fuertes, flojos y sin ingreso, ingreso típico, gastos del negocio y del hogar, otros ingresos del hogar, cuotas de otros créditos) con `client.beta.messages.parse(..., output_format=...)` (o `compat_parse` con Devlum) y esfuerzo `low`, más hasta 5 notas para el asesor. También lee de apuntes cortos el préstamo que pidió el cliente (monto, plazo, TEA y primera cuota: solo los copia, nunca los propone), lo que declara de sus deudas (calificación SBS sugerida con reglas prudentes, siempre "confírmalo en la central de riesgos") y el giro del catálogo (id → nombre de `business_types`). Lo fuera de los límites de `ScheduleRequest`, un giro que no existe o una sección con otro formato se descartan (null) con una nota, sin invalidar el perfil. Solo extrae: nunca decide la cuota.
- `explanation.py`: cronograma elegido → explicación para el cliente con las cifras del optimizador; el plan B siempre como oferta que el cliente decide. Si el texto dice que el plan B "se activa solo", se descarta y se usa la plantilla.
- Respaldo: `POST /profile` devuelve el perfil de ejemplo sin LLM, y **503** con un mensaje en español si el LLM falla o tarda, para que el frontend muestre el formulario manual. `POST /schedules/explanation` nunca falla por el LLM. La demo no depende del LLM.
- **Velocidad (streaming):** con Devlum, el sustento para el comité tarda ~25 s en llegar completo sin streaming. Con `"stream": true` el primer texto llega a ~9 s y termina a ~14 s con `claude-sonnet-5-5`, o a ~5 s y ~9 s con `claude-haiku-5-5`. Por eso el frontend usa `POST /schedules/committee-report/stream` y `/schedules/explanation/stream` (`agent/streaming.py`, `api/sse.py`; proveedor compatible con OpenAI: `compat_stream` lee el SSE de Chat Completions; Claude: `client.beta.messages.stream` con los mismos parámetros y el respaldo del servidor) y precarga ambos textos (el modelo por defecto es `claude-haiku-5-5`, por velocidad) apenas se calcula el cronograma. Para ir aún más rápido se puede usar `LLM_MODEL=claude-haiku-5-5` (el modelo no se cambia en el código: es configuración; conviene revisar antes la calidad de los textos con ese modelo).

### 6.7 Cartera y exposición (`domain/portfolio.py`, `domain/exposure.py`)
- Misma cartera sintética con fijo / estacional / estacional + plan B → % en atraso en escenario Niño, **refinanciaciones evitadas** y VP para la Caja. Los refinanciados dañan la calidad de cartera y los incentivos del asesor.
- Mapa: qué parte de la cartera depende de zonas y rubros proveedores en peligro de inundación.

### 6.8 Alerta temprana y planificación regional (`domain/early_warning.py`, `domain/planning.py`)
- **Alerta temprana (créditos nuevos):** si la zona supera `ZONE_ALERT_THRESHOLD` y el plazo se cruza con la temporada de riesgo, se recomienda el **plazo máximo para terminar de pagar antes de las lluvias**, un préstamo pequeño durante las lluvias y el normal después. Es una **recomendación** para el asesor: nunca niega el crédito.
- **Planificación (gerente de negocios y regionales):** por zona × mes, riesgo climático, cartera expuesta y un **ajuste sugerido de la meta de colocación** (menor en meses de riesgo en zonas expuestas) y del **peso de la cobranza**. Considera las campañas (`PERU_CAMPAIGNS`: campaña escolar feb-mar, Día de la Madre may, Fiestas Patrias jul, Navidad dic): en una zona donde los giros de la campaña pesan al menos el 25 % de la cartera, la meta no baja de 0.8 salvo riesgo climático muy alto (≥ 0.7). La meta en soles parte de la colocación media mensual de la zona (últimos 12 meses de la cartera).
- **Cobranza prioritaria (`domain/collection.py`):** para cada crédito de la zona con cuota en el mes, compara la cuota con el excedente esperado del hogar en cada escenario (ponderado por el estado ENFEN) y sugiere llamar antes del vencimiento, visitar u ofrecer el plan B (solo en meses de riesgo de la zona y si el cliente acepta).
- **Usuarios:** la planificación es para los gerentes; el asesor ve una versión **simple** (semáforo de la zona, producto recomendado y cronograma).

---

## 7. Plan de trabajo (por prioridad)

Trabajamos en este orden. **No se pasa a la siguiente fase sin que la anterior funcione de punta a punta.**

### Fase 0 — Esqueleto ✅
- [x] `pyproject.toml`, FastAPI con `/health` y todos los endpoints con el contrato de la sección 4.
- [x] Frontend ya puede consumir (OpenAPI en `/docs`).

### Fase 1 — Funcionalidad crítica mínima ✅ (meta: 3/5 asegurado)
- [x] Perfiles de temporada **simples** por giro (BCRP).
- [x] Escenarios con tabla por estado ENFEN (probabilidades del ICEN y ajuste de los comunicados).
- [x] Simulación Monte Carlo + optimizador lineal (cuantiles).
- [x] `POST /schedules` real con los 3 cronogramas, P(atraso) y VP.
- [x] `PUT /enfen/status` recalcula.

### Fase 2 — Demo completa
- [x] Período de gracia total y parcial (ciclo productivo, ingresos del hogar).
- [x] Plan B por zona, con disparador y recuperación; se ofrece, el cliente lo acepta y el asesor lo confirma (`/evaluations/{id}/plan-b`).
- [x] Alerta temprana en `POST /schedules` y `GET /planning/zones` para gerentes regionales.
- [x] `POST /profile` y explicación con LLM (+ fallback).
- [x] Cartera sintética en Supabase: comparación fijo / estacional / plan B, con refinanciaciones evitadas.
- [x] Exposición SUNAT × CENEPRED por zona (`GET /exposure`, un punto por distrito; los polígonos quedan para después).
- [x] Sesión de Supabase Auth en toda la API, con roles.
- [x] Casos de demo de **giros y zonas distintos** con los datos reales, entre ellos uno agrícola con período de gracia y uno en zona de alto riesgo con alerta temprana, probados en CI ([casos](docs/backend/casos-demo.md)).
- [x] Despliegue en Google Cloud Run: API y frontend, con `deploy/cloudrun/desplegar.sh` ([guía](docs/despliegue.md)). Falta un dominio propio: algunas redes bloquean `*.run.app`.

### Fase 3 — Mejoras si sobra tiempo
- [x] Modelo jerárquico bayesiano (PyMC), ajustado fuera de línea por sector del BCRP: temporada y volatilidad del ingreso por sector ([§2.12](docs/backend/fuentes-datos-etl.md#212-modelo-bayesiano-de-la-temporada-y-la-volatilidad-sector_seasonality_bayes-sector_income_volatility)); no hay nivel por zona por falta de datos de ingreso zonal.
- [x] Calibración con años análogos: golpe por sector con el ICEN y las series del BCRP (1998, 2017, 2023); lluvia por zona en esos años.
- [x] Contagio por rubro proveedor: el golpe del giro es el máximo entre el suyo y 0.5 × el de su proveedor (`SUPPLIER_CONTAGION`, supuesto sin fuente; `cash_flow.drop_by_scenario`).

### Fase 4 — De la entrevista sobre el ciclo del negocio ([decisiones](docs/entrevista-ciclo-negocio.md#3-decisiones-y-cambios))
- [x] Mostrar la fase del ciclo (creciente, cima, declive, valle) en `POST /schedules`.
- [x] Anclar el ingreso evaluado al mes de la evaluación: `evaluation_month` opcional en `ClientProfile`; sin él, el ingreso sigue siendo el promedio.
- [x] Actividad principal de cada zona (padrón SUNAT): tabla, respaldo y uso en el sustento para el comité.
- [x] Peso de la actividad de la zona en la temporada del cliente (`season.client_seasonality`): solo en zonas confiables de agro, agroexportación, pesca o pecuario; hoy aplica en Paiján, Pacanga y Pueblo Nuevo.
- [x] Sustento para el comité de créditos (`POST /schedules/committee-report`).
- [x] Revertir un cambio de cronograma que el cliente no quiere (`revert` en el plan B).

### Plan de contingencia (de la propuesta, sección 8)
Si el tiempo no alcanza: **perfiles de temporada simples por giro y 3 escenarios en lugar de 4**. La funcionalidad crítica sigue igual.

---

## 8. Cómo levantar el backend

```bash
# en la raíz: generar .env desde .env.equipo (ver docs/entorno.md)
npx -y @dotenvx/dotenvx@2.38.2 decrypt -f .env.equipo --stdout --no-armor --no-native > .env

cd backend
uv sync                                          # dependencias (Python 3.13 lo descarga uv)
uv run --group etl python scripts/<fuente>.py    # generar data/processed/ (solo la primera vez)
uv run uvicorn app.main:app --reload             # http://localhost:8000/docs
uv run pytest
```

Con Docker (igual que en el VPS), desde la raíz:

```bash
docker compose up --build -d                                # API en http://localhost:8000/docs
docker compose --profile etl run --rm duckdb-catalogo       # (re)construye el catálogo DuckDB
docker compose restart api                                  # para que la API abra el catálogo nuevo
```

La imagen (`backend/Dockerfile`) instala solo las dependencias de producción desde `uv.lock`, corre sin root y monta `backend/data` en `/data` en solo lectura. Usa **un solo proceso** de uvicorn: el estado ENFEN vive en memoria hasta que se guarde en Supabase.

Convenciones de código: [`backend/CONVENCIONES.md`](backend/CONVENCIONES.md). Guía general del repositorio: [`AGENTS.md`](AGENTS.md).

Variables de entorno principales (`.env.equipo`):

```dotenv
LLM_API_KEY=
LLM_MODEL=
DATA_DIR=./data                # relativo a backend/; en Docker siempre es /data
OFFLINE_MODE=false             # true → usa data/fallback y desactiva el LLM
LATE_EPSILON=0.10              # umbral de probabilidad de atraso por mes
SURPLUS_ALPHA=0.40             # cuota máxima como % del excedente proyectado (regla del experto)
CAPACITY_BETA=0.30             # cuota mínima como % del excedente en meses con ingreso
ZONE_ALERT_THRESHOLD=0.30      # probabilidad de impacto desde la que una zona activa plan B y alerta temprana
TOTAL_COST_CAP=0.05            # costo extra máximo para el cliente vs cuota fija
```

> Los valores de `LATE_EPSILON`, `SURPLUS_ALPHA`, `CAPACITY_BETA`, `ZONE_ALERT_THRESHOLD` y `TOTAL_COST_CAP` son **supuestos** hasta que la Caja los defina.
> Los umbrales de negocio (semáforo del asesor, piso de la meta en campaña, cortes de cobranza) también: variables `POLICY_*`, detalle en [`docs/supuestos-a-validar.md`](docs/supuestos-a-validar.md).

---

## 9. Convenciones del equipo

- **Se trabaja en `main`**, que debe funcionar siempre para la demo: commits pequeños y `git pull --rebase` antes de cada push.
- **Commits:** `<tipo>(<ámbito>): <descripción>` en español, por ejemplo `feat(motor): agrega restricción de VP`. Detalle en [`AGENTS.md`](AGENTS.md#commits); el hook `commit-msg` lo revisa.
- **Contrato primero:** cualquier cambio en `schemas/` se avisa al frontend antes de hacer merge, y se anota en [`docs/avisos-frontend.md`](docs/avisos-frontend.md).
- **Tests mínimos obligatorios** en `domain/`: el optimizador siempre cumple `VP ≥ VP fijo` y `c_t ≥ c_min`; el plan B solo se activa con disparador.
- **Tiempos:** `POST /schedules` < 60 s (objetivo < 5 s). Medir y devolver `compute_time_ms`.
- **No versionar** datos pesados, `.env` ni API keys.

---

## 10. Dependencias y preguntas abiertas al product owner

Cada respuesta cambia lo que construimos. Mientras no lleguen, trabajamos con el **supuesto** indicado:

| # | Pregunta | Supuesto mientras tanto |
| --- | --- | --- |
| 1 | ¿Los datos sintéticos traen **giro y zona** de cada cliente + historial de pagos mes a mes? | Los generamos nosotros: 600 créditos sobre el padrón SUNAT (giro según la mezcla de cada zona) y 86.8 % sin RUC (ComexPerú con la ENAHO 2024), en Supabase y en `data/fallback/` |
| 2 | ¿El ajuste pactado se trata como **condición original** o como **reprogramación**? | Reprogramación **preaprobada y voluntaria**: el cliente la acepta (experto). El backend no modela provisiones |
| 3 | ¿Qué **indicador** define que un cronograma es mejor? | **Respondida:** un punto intermedio entre la cuota del cliente y la recuperación de la Caja. Mostramos cuota y costo total (cliente), VP y tiempo de recuperación (Caja), P(atraso), presión de pago y refinanciaciones evitadas |
| 4 | ¿La Caja ofrece **período de gracia** en capital de trabajo o solo en crédito agrícola? | **Respondida:** el crédito agrícola se paga al vencimiento (cosecha) y el refinanciamiento admite gracia de hasta 3 meses. Mantenemos la gracia cuando el perfil tiene meses sin ingreso |
| 5 | ¿Qué **roles** usan la herramienta? | **Respondida con las entrevistas:** `asesor` (evalúa en la visita) y `gerente` (de negocios o regional: planifica por zona). La API exige sesión y limita la planificación, la cartera y el cambio de estado ENFEN a los gerentes. El comité de créditos no usa la app: usa el sustento que le lleva el asesor |
| 6 | ¿Con qué **tasa** se descuenta el VP y se incluye la **pérdida esperada**? | Sin respuesta: TEA del crédito, sin pérdida esperada |
| 7 | ¿Cuánto **más** puede pagar el cliente en total frente a la cuota fija? | Sin respuesta: `TOTAL_COST_CAP=0.05` |
| 8 | ¿Entra el **simulador de reprogramación y refinanciamiento** (6.9)? | **Hecho:** `POST /restructuring/simulation` |
| 9 | ¿Cuál es el **factor de capacidad por producto** y sobre qué se aplica: el disponible o el saldo neto? ([entrevista](docs/entrevista-ciclo-negocio.md)) | `SURPLUS_ALPHA=0.40` sobre el excedente del hogar |
| 10 | En los meses del **valle**, ¿se puede no cobrar nada o solo el interés aunque haya algo de ingreso? | Cuota mínima (`CAPACITY_BETA`) salvo en los meses sin ingreso |
| 11 | ¿El sistema de la Caja admite **cuotas con períodos distintos** (20, 40, 60 días)? | Cuotas mensuales de monto variable |
| 12 | ¿Qué espera ver el **comité** para aprobar un cronograma no uniforme? | Características → perfil y fuentes → fase del ciclo → cuota máxima por mes → comparación con la cuota fija |
| 13 | ¿Qué **umbrales** usa la Caja para el semáforo del asesor, la meta de colocación en campaña y la cobranza preventiva? | Los propusimos nosotros, sin validar: 7 umbrales configurables (`POLICY_*`), cada uno con su pregunta concreta en [`docs/supuestos-a-validar.md`](docs/supuestos-a-validar.md) |

Otras dependencias:
- Internet en el hub para ENFEN y LLM → hay **respaldo con datos guardados** (`OFFLINE_MODE`).

### Fuera de alcance
- Integración con los sistemas de la Caja.
- Redacción legal de la cláusula del plan B.
- Consulta a centrales de riesgo (Sentinel, Equifax): el récord histórico lo revisa el asesor.
- Validación con clientes reales (siguiente paso: piloto).
