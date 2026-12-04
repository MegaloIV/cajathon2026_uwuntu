# Avisos para el equipo de frontend

Cambios del backend que afectan al frontend: contrato de la API, autenticación, datos y cosas por venir. **Leer después de cada `git pull`.** Los avisos van del más nuevo al más antiguo.

- **Quién escribe aquí:** el backend agrega un aviso con cada cambio en `backend/app/schemas/` o en el comportamiento de un endpoint, en el mismo commit (regla 10 de [AGENTS.md](../AGENTS.md)).
- **Dudas o desacuerdos:** escribirle a Jeffry (API) antes de adaptar el código, no después.
- **La referencia exacta** siempre es el OpenAPI de la API corriendo: `http://localhost:8000/docs` en local y `https://<API_DOMAIN>/docs` en el VPS. El contrato resumido está en el [README, sección 4](../README.md#4-contrato-de-la-api-para-que-frontend-trabaje-en-paralelo).

| Tipo | Qué significa |
| --- | --- |
| **Acción requerida** | Sin el cambio, algo deja de funcionar |
| **Nuevo** | Hay algo nuevo para usar; lo que ya existe sigue igual |
| **Informativo** | Cambia el comportamiento o los datos, no la forma |
| **Propuesto** | En discusión: **no implementar todavía** |

---

## Pendientes de leer: resumen

| Fecha | Aviso | Tipo |
| --- | --- | --- |
| 04/12/2026 | [El cronograma recomendado puede ser la cuota fija](#2026-12-04-el-cronograma-recomendado-puede-ser-la-cuota-fija) | Informativo (frontend ya adaptado) |
| 04/12/2026 | [`POST /profile` también llena el crédito, las centrales y el giro](#2026-12-04-post-profile-también-llena-el-crédito-las-centrales-y-el-giro) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [La explicación y el sustento llegan a trozos (streaming)](#2026-12-04-la-explicación-y-el-sustento-llegan-a-trozos-streaming) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Id real del crédito en la cobranza prioritaria](#2026-12-04-id-real-del-crédito-en-la-cobranza-prioritaria) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Nombre del asesor en el historial y en la reprogramación](#2026-12-04-nombre-del-asesor-en-el-historial-y-en-la-reprogramación) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Semáforo de cada cronograma en `POST /schedules`](#2026-12-04-semáforo-de-cada-cronograma-en-post-schedules) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Semáforo en el historial de evaluaciones](#2026-12-04-semáforo-en-el-historial-de-evaluaciones) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Reprogramación: zona del negocio, gerente regional y enlace directo](#2026-12-04-reprogramación-zona-del-negocio-gerente-regional-y-enlace-directo) | **Acción requerida** (frontend ya adaptado) |
| 04/12/2026 | [Solicitudes de reprogramación: del pedido del cliente al contrato nuevo](#2026-12-04-solicitudes-de-reprogramación-del-pedido-del-cliente-al-contrato-nuevo) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Centrales de riesgo, eventos esperados y vista simple del asesor](#2026-12-04-centrales-de-riesgo-eventos-esperados-y-vista-simple-del-asesor) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Campañas, meta en soles y cobranza prioritaria en la planificación](#2026-12-04-campañas-meta-en-soles-y-cobranza-prioritaria-en-la-planificación) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Historial de evaluaciones y gerente regional](#2026-12-04-historial-de-evaluaciones-y-gerente-regional) | Nuevo (frontend ya adaptado) |
| 04/12/2026 | [Dos roles: asesor y gerente](#2026-12-04-dos-roles-asesor-y-gerente) | Informativo (frontend ya adaptado) |
| 04/12/2026 | [El sustento del comité se reutiliza (más rápido)](#2026-12-04-el-sustento-del-comité-se-reutiliza-más-rápido) | Informativo |
| 04/12/2026 | [Impacto confirmado por lluvia (informativo)](#2026-12-04-impacto-confirmado-por-lluvia-informativo) | Nuevo |
| 04/12/2026 | [Presión de pago junto a P(atraso)](#2026-12-04-presión-de-pago-junto-a-patraso) | Nuevo |
| 04/12/2026 | [`evaluation_month` en el perfil](#2026-12-04-evaluation_month-en-el-perfil) | Nuevo |
| 04/12/2026 | [La temporada considera la zona y el rubro proveedor](#2026-12-04-la-temporada-considera-la-zona-y-el-rubro-proveedor) | Informativo |
| 03/12/2026 | [Validaciones más estrictas en las entradas](#2026-12-03-validaciones-más-estrictas-en-las-entradas) | **Acción requerida** |
| 03/12/2026 | [P(atraso) con ahorro acumulado](#2026-12-03-patraso-con-ahorro-acumulado) | Informativo |
| 03/12/2026 | [Sustento para el comité de créditos](#2026-12-03-sustento-para-el-comité-de-créditos) | Nuevo |
| 03/12/2026 | [Fase del ciclo en `POST /schedules`](#2026-12-03-fase-del-ciclo-en-post-schedules) | Nuevo |
| 03/12/2026 | [Acción `revert` en el plan B](#2026-12-03-acción-revert-en-el-plan-b) | Nuevo |
| 03/12/2026 | [La API pide sesión de Supabase Auth](#2026-12-03-la-api-pide-sesión-de-supabase-auth) | **Acción requerida** |
| 03/12/2026 | [Los giros y las zonas son los reales](#2026-12-03-los-giros-y-las-zonas-son-los-reales) | **Acción requerida** |
| 03/12/2026 | [Flujo del plan B y `evaluation_id`](#2026-12-03-flujo-del-plan-b-y-evaluation_id) | Nuevo |
| 03/12/2026 | [`POST /profile`: 503 si el LLM falla](#2026-12-03-post-profile-503-si-el-llm-falla) | **Acción requerida** |
| 03/12/2026 | [`other_debt_payments` en el perfil](#2026-12-03-other_debt_payments-en-el-perfil) | **Acción requerida** |
| 03/12/2026 | [Simulador de reprogramación y refinanciamiento](#2026-12-03-simulador-de-reprogramación-y-refinanciamiento) | Nuevo |
| 03/12/2026 | [Cartera, planificación y exposición con datos reales](#2026-12-03-cartera-planificación-y-exposición-con-datos-reales) | Informativo |

---


## 2026-12-04: El cronograma recomendado puede ser la cuota fija

**Informativo: el frontend ya está adaptado** (`src/api/schema.d.ts`, `EvaluationView.tsx` abre la evaluación en `summary.recommended_schedule`). La forma de la respuesta no cambia.

- **Motor:** el cronograma estacional ahora cuida también la **caja acumulada**: no carga la cuota alta en el primer mes fuerte, cuando el cliente todavía no tiene nada ahorrado. En los créditos que superan la capacidad de pago, el estacional ya no atrasa más que el fijo (zapatero de la demo: 16 % → 8 %, fijo 8 %). En los casos sanos no cambia nada.
- **`summary.recommended_schedule`** puede ser **`fixed`** (el tipo ya lo permitía): pasa cuando la cuota fija atrasa claramente menos (2 puntos o más) y no deja más presión de pago. El resumen lo explica en `reasons`.
- **`recommended_kind`** del historial (`GET /evaluations`) ahora sale del resumen guardado, y también puede ser `fixed`. En evaluaciones sin resumen sigue la regla anterior.

## 2026-12-04: `POST /profile` también llena el crédito, las centrales y el giro

**Nuevo: el frontend ya está adaptado** (`src/api/schema.d.ts`, `src/features/evaluation/EvaluationView.tsx` → `applyProfile`, `ConversationImport.tsx`). Antes, de unos apuntes como "gana 4000 al mes… quiere 6k a un año con tea de 32%… no es moroso" solo se llenaban el flujo de caja y la temporada. Lo que ya existía no cambia: los campos nuevos de `ProfileResponse` son opcionales y llegan en `null` sin LLM (`origin: "demo"`) o si la conversación no los dice.

- **`loan_request`** (`RequestedLoanModel` o `null`): `amount` (soles), `term_months`, `annual_rate` (en decimales: `0.32` = 32 %) y `first_payment_month` (`YYYY-MM`), cada uno `null` si el cliente no lo dijo. Es lo que el cliente **pidió**: el asistente solo lo copia, nunca lo propone (regla 3). Lo que queda fuera de los límites de `ScheduleRequest` llega en `null` con una nota en `notices`.
- **`credit_bureau`** (`CreditBureauModel` o `null`): calificación SBS **sugerida** a partir de lo que declara el cliente ("no es moroso" → `normal`; atrasos actuales → `has_overdue_debts: true` y al menos `cpp`). No es la central de riesgos: siempre llega con la nota "Confírmalo en la central de riesgos".
- **`business_type`** (id de `/catalogs/business-types` o `null`): el giro que corresponde a la conversación; solo ids que existen en el catálogo. Si es distinto del enviado en la petición, llega una nota en `notices` y el frontend avisa al cambiarlo.
- **`notices`**: el primero sigue siendo el aviso general; desde el segundo, las notas del asistente para el asesor (datos que faltan, supuestos, campos descartados). Hay que mostrarlas todas.
- **En el frontend:** `applyProfile` llena además el monto, el plazo, la TEA (en %), la primera cuota (solo si es una de las opciones; si no, una nota), las centrales de riesgo y el giro (con un aviso si cambia). Las notas del asistente se ven en un bloque descartable debajo de la conversación, y el botón "Llenar el perfil" muestra un spinner mientras espera.

## 2026-12-04: La explicación y el sustento llegan a trozos (streaming)

**Nuevo: el frontend ya está adaptado** (`src/api/client.ts` → `streamPost`, `src/api/endpoints.ts`, `src/features/evaluation/aiTexts.ts`, `liveText.ts`, `ClientExplanation.tsx`, `CommitteeNote.tsx` y `EvaluationView.tsx`). El sustento tardaba ~25 s en aparecer de golpe; ahora el primer texto se ve a los ~5-9 s y se va completando. Los endpoints de siempre no cambian.

- **Endpoints nuevos**, con el mismo cuerpo, la misma sesión y los mismos roles que los de siempre (asesor y gerente): `POST /schedules/explanation/stream` y `POST /schedules/committee-report/stream`. Responden `text/event-stream` (SSE). Los errores siguen siendo JSON y llegan **antes** de abrir el stream: 401, 422 (cronograma sin cuotas, giro o zona fuera del catálogo…), etc.
- **Eventos** (cada `data:` es un JSON en una línea):
  - `facts` (solo el sustento, primero): todo lo de `CommitteeReportResponse` menos `text` y `origin` (`chosen_schedule`, `cycle`, `capacity`, `zone_main_activity`, `sources`). Con eso ya se puede dibujar el gráfico de capacidad mientras llega el texto.
  - `delta` `{text}`: un trozo más; se pega al final de lo recibido.
  - `replace` `{text}`: reemplaza **todo** lo recibido por la plantilla. Llega sin LLM, si el LLM falla o se corta a mitad, o si el texto terminado presenta el plan B como automático (la misma revisión de siempre, que solo se puede hacer al final).
  - `done` `{text, origin}`: el texto definitivo (`origin`: `llm` o `template`). Usar este `text` como el final.
- **Caché:** el stream del sustento comparte la caché con `POST /schedules/committee-report`. Si ya estaba guardado, llega `facts`, un solo `delta` con todo el texto y `done`.
- **En el frontend:** `streamPost(path, body, onEvent, signal)` lee el stream con `fetch` + `ReadableStream` y la misma sesión que `request`. Si el stream falla (sin conexión, 5xx, se corta antes de `done`), se pide al endpoint de siempre sin streaming; con 400, 401, 403, 413 o 422 se muestra el error. Mientras llega el texto se ve "Escribiendo…"; compartir, copiar e imprimir aparecen al terminar.
- **Precarga:** apenas `POST /schedules` responde, `EvaluationView` arranca en segundo plano el sustento y la explicación del cronograma que se muestra primero (`preloadTexts`). Al abrirlos ya están avanzados o listos, sin pedirlos dos veces (`LiveTexts` recuerda por llave). Si se calcula otra solicitud o se sale de la pantalla, lo que siga en camino se cancela con `AbortController`.

## 2026-12-04: Id real del crédito en la cobranza prioritaria

**Nuevo: el frontend ya está adaptado** (`src/features/planning/CollectionPanel.tsx`). Cada crédito de `GET /planning/collection` trae ahora su id en la cartera:

- `loan_id` (nuevo): el uuid de `public.portfolio_loans` cuando la cartera viene de Supabase, o el `id` de la copia local (`data/processed/portfolio.parquet` o `data/fallback/portfolio.json`). Si la cartera no trae ids (la de demostración o un archivo sin columna `id`), es un uuid estable derivado de los datos del crédito: no cambia entre arranques.
- `loan_ref` sigue, pero ya no es un hash de los montos: es una referencia corta sacada del id (`CR-` y sus 8 primeros caracteres; `-2`, `-3`… si dos se repiten en la lista). Sirve para leerla en voz alta; para buscar el crédito, usar `loan_id`.
- En la tabla se muestra `loan_ref` con un botón para copiar el `loan_id` completo. Usar `loan_id` como `key` de las filas.
- **Privacidad:** igual que antes, sin nombres, DNI ni RUC (la tabla `portfolio_loans` no los tiene; del RUC solo guarda `has_ruc`).

## 2026-12-04: Nombre del asesor en el historial y en la reprogramación

**Nuevo: el frontend ya está adaptado** (`src/features/history/`, `src/features/restructuring/RecentRequests.tsx` y `RequestFlow.tsx`, `src/lib/advisor.ts`). El gerente ya no ve al asesor solo como un id corto:

- `GET /evaluations` y `GET /evaluations/{id}` (en `summary`), y `GET /restructuring/requests` y `GET /restructuring/requests/{id}` (también en la respuesta de `POST /restructuring/requests` y de `POST .../status`) traen `advisor_name` y `advisor_agency`, de `perfiles.nombre` y `perfiles.agencia`. Son `null` si el asesor no tiene perfil, si el nombre está en blanco o con `AUTH_REQUIRED=false`: entonces se muestra el id corto (`advisorLabel()` en `src/lib/advisor.ts`).
- Vienen para todos los roles (al asesor le llega su propio nombre), pero la interfaz solo los muestra al gerente: el asesor solo ve lo suyo.
- **Filtro por asesor (solo gerentes):** `GET /evaluations?advisor_id=<uuid>`. Al asesor no le cambia nada (siempre ve solo las suyas). Los asesores para el selector salen de `GET /evaluations/advisors` (403 al asesor): `{advisors: [{id, name, agency, evaluations}], region}`, por nombre y los sin nombre al final; el gerente regional ve solo los que tienen evaluaciones en su región, y `evaluations` cuenta solo esas.
- **Privacidad:** el nombre del asesor es dato del personal de la Caja, no del cliente. Se muestra en la interfaz, pero nunca va al LLM: el sustento para el comité y la explicación al cliente se arman sin el historial ni los perfiles (`backend/tests/agent/test_staff_privacy.py`).

## 2026-12-04: Semáforo de cada cronograma en `POST /schedules`

**Nuevo: el frontend ya está adaptado** (`src/features/evaluation/SchedulesSection.tsx`, `src/features/home/advisorStats.ts`). Cada cronograma de `schedules[]` en `POST /schedules` trae `light`: `green`, `amber` o `red`, solo por su `p_late_weighted` y con los umbrales de la API (`POLICY_AMBER_P_LATE`, `POLICY_RED_P_LATE`; 0.15 y 0.40 por defecto). Rojo es "probabilidad de atraso alta".

- **No fijar umbrales de P(atraso) en la interfaz.** La tarjeta "Probabilidad de atraso" de la tabla de cronogramas se resalta con `light === "red"` (antes, con 0.4 fijo). El historial ya usa el `light` de cada fila y se quitó el respaldo con 0.15 / 0.40 de `advisorStats.ts`.
- Es distinto del `summary.light` (la vista simple del asesor), que además suma el récord en las centrales de riesgo y la alerta temprana, y es el del cronograma recomendado.
- Puede ser `null` en una evaluación guardada antes de este campo (`GET /evaluations/{id}`): sin semáforo, no se resalta nada. `POST /schedules/explanation` acepta el cronograma con o sin `light`.

## 2026-12-04: Semáforo en el historial de evaluaciones

**Nuevo: el frontend ya está adaptado** (`src/features/home/advisorStats.ts`, `RecentEvaluations.tsx`). Cada fila de `GET /evaluations` (y el `summary` de `GET /evaluations/{id}`) trae `light`: `green`, `amber` o `red` según `p_late_weighted`, con los umbrales de la API; `null` si no hay probabilidad de atraso. Como antes, sin la central de riesgos ni la alerta temprana (esas solo están en el `summary` de `POST /schedules`).

- Los umbrales (0.15 y 0.40 por defecto) son supuestos sin validar con la Caja y ahora se configuran en el backend (`POLICY_AMBER_P_LATE`, `POLICY_RED_P_LATE`; ver [supuestos-a-validar.md](supuestos-a-validar.md)). Por eso el frontend ya no los repite: usa `light` y solo cae a 0.15 / 0.40 si una API anterior no lo manda.
- Lo mismo vale para el piso de la meta en campaña y los cortes de cobranza de `/planning`: la forma de las respuestas no cambia, pero los valores pueden ser otros si el backend los configura. No fijar 0.8 ni 0.7 en la interfaz.

## 2026-12-04: Reprogramación: zona del negocio, gerente regional y enlace directo

**Acción requerida: el frontend ya está adaptado** (`src/features/restructuring/`, `src/features/home/FollowUp.tsx`, `src/App.tsx`). Hasta ahora las solicitudes de reprogramación no guardaban la zona y el gerente regional veía todas. Migración `20261204000010_restructuring_zone` (columna `restructuring_requests.zone_id`, referencia a `zones`).

| Endpoint | Qué cambia |
| --- | --- |
| `POST /restructuring/requests` | Campo nuevo **obligatorio** `zone_id` (id de `/catalogs/zones`). Sin él, con un formato inválido o con una zona que no está en el catálogo → 422 |
| `GET /restructuring/requests` | Mismo alcance que `GET /evaluations`: asesor, las suyas; gerente de negocios, todas; **gerente regional, solo las de zonas de su región**. La respuesta trae `region` (la región a la que se limitó; `null` si no se limitó) |
| `GET /restructuring/requests/{id}` y `POST …/{id}/status` | La de otro asesor o, para el gerente regional, la de otra región → 404 |

- `RestructuringRequestSummary` (y por eso `RestructuringRequestDetail`) trae `zone_id`, `zone_name` y `region`. Son `null` solo en las solicitudes registradas antes de este cambio: esas las ven su asesor y el gerente de negocios, pero ningún gerente regional.
- En la interfaz: selector **Zona del negocio** (con `SelectField` y `GET /catalogs/zones`) en el primer paso; sin zona no se puede simular ni registrar. La zona aparece en la lista de solicitudes recientes y en el seguimiento. La vista de reprogramación muestra el aviso "Viendo solo …" al gerente regional, como el historial.
- **Enlace directo:** la solicitud abierta queda en la URL como `?restructuring=<id>` (como `?evaluation=<id>` en el historial). Al abrir la app con ese parámetro se entra al módulo de reprogramación con esa solicitud y su seguimiento (o su contrato); al elegir una solicitud de la lista, la URL cambia; y en el inicio del asesor, tocar una reprogramación pendiente abre esa solicitud, no solo la lista.

## 2026-12-04: Solicitudes de reprogramación: del pedido del cliente al contrato nuevo

**Nuevo: el frontend ya está adaptado** (`src/features/restructuring/`). `POST /restructuring/simulation` sigue igual (en su cuerpo, `affordable_installment` ahora aparece al final del esquema; los campos no cambian).

Según el experto financiero, se reprograma **solo si el cliente lo solicita**, con una **nueva evaluación** (flujo de caja completo, no una cuota escrita a mano), revisando la central de riesgos antes de confirmar. Migración `20261204000009_restructuring_requests` (tablas `restructuring_requests` y `restructuring_status_history`).

| Endpoint | Qué hace |
| --- | --- |
| `POST /restructuring/evaluation` | Nueva evaluación (`RestructuringEvaluationRequest`: datos del crédito + `profile` como en `POST /schedules`) → `capacity` (ingreso promedio del negocio, balance del hogar, saldo neto, `surplus_alpha`, `affordable_installment`) y `options`. No guarda nada; funciona sin base |
| `POST /restructuring/requests` | Registra la solicitud (201): `client_requested` (obligatorio y `true`; si no, 422), `overindebtedness_checked`, `evaluation`, `chosen_kind` (`reschedule`/`refinance`; si no aplica, 422) y `note` |
| `GET /restructuring/requests?limit=20` | Recientes primero (`RestructuringRequestList`). Asesor: las suyas; gerente: todas |
| `GET /restructuring/requests/{id}` | `RestructuringRequestDetail`: evaluación, capacidad, opción elegida, `allowed_actions`, historial y `contract`. Ajena → 404 |
| `POST /restructuring/requests/{id}/status` | `{action, note, overindebtedness_checked}`: `offer`, `accept`, `reject`, `confirm` |

- Estados: `requested → offered → accepted | rejected`; `accepted → confirmed`. Transición inválida → 409. El historial empieza con el alta (`from_status: null`).
- `confirm` exige `overindebtedness_checked: true` (si no, 422) y emite el **contrato nuevo** (`contract`): número (`RP-…` reprogramación, `RF-…` refinanciamiento), monto, TEA, plazo, cuota, gracia, primer y último mes, costo total, cuotas y un `text` con las condiciones.
- Sin base (OFFLINE_MODE o sin `DATABASE_URL`): las solicitudes responden 503; la evaluación y la simulación siguen funcionando.
- En la interfaz: casilla "El cliente lo solicitó" (obligatoria), flujo de caja y meses sin ingreso, alternativas con la cuota pagable, **Registrar solicitud**, botones del flujo con la casilla de central de riesgos para confirmar, historial, contrato nuevo y lista de solicitudes recientes. La simulación y el contrato se imprimen o comparten con `ShareActions`.

## 2026-12-04: Centrales de riesgo, eventos esperados y vista simple del asesor

**Nuevo: el frontend ya está adaptado** (`src/features/evaluation/`: `CreditBureauFields`, `ExpectedEventsEditor`, `AdvisorSummaryCard`). Viene de las entrevistas: el experto financiero evalúa con tres variables (récord en las centrales de riesgo, cuantitativa y cualitativa) y el mentor pide algo muy simple para el asesor. Todo es opcional: una solicitud sin los campos nuevos responde igual que antes, más `summary`.

**Entrada de `POST /schedules`** (y de `POST /schedules/committee-report`, que usa el mismo cuerpo), dos campos opcionales:

| Campo | Qué es |
| --- | --- |
| `credit_bureau` | `{ "sbs_rating": "normal" \| "cpp" \| "deficient" \| "doubtful" \| "loss", "has_overdue_debts": false }` o `null`. CPP o peor, o deudas vencidas, sube la alerta temprana y agrega la razón; `doubtful`/`loss` → "No otorgar… derivar a comité" |
| `expected_events` | Lista (hasta 10) de `{ "description", "start_month": "YYYY-MM", "duration_months", "income_change_percent" }`: descripción de 1 a 80 caracteres, de 1 a 60 meses, cambio del ingreso de −100 a menos de 0 (−30 = baja 30 %). Baja el ingreso del negocio de esos meses **antes de simular**: cambia P(atraso), presión de pago y el cronograma estacional. −100 deja el mes sin ingreso (va con gracia). Los meses fuera del plazo no cuentan y `notices` lo avisa |

- Modelos estrictos: `"-30"` (texto), `1.5` meses, `has_overdue_debts: 1` o campos desconocidos → 422.
- **Privacidad:** la descripción del evento nunca va al LLM. Al sustento del comité (y al LLM) solo llega `evento: -30 % de ingresos de julio a agosto de 2027` y la calificación agregada (`calificación SBS CPP (con problemas potenciales), sin deudas vencidas`).

**Respuesta de `POST /schedules`:**

- `summary` (nuevo, `AdvisorSummaryModel`): `light` (`green`, `amber`, `red`), `decision` (`grant`, `grant_with_care`, `refer_to_committee`), `recommendation` (una frase), `recommended_schedule` (`seasonal_plan_b` si hay plan B que ofrecer; si no, `seasonal`), `min_installment` y `max_installment` (fuera de la gracia) y `reasons`. Rojo: dudoso o pérdida, o P(atraso) ponderada del recomendado ≥ 40 %; ámbar: CPP, deficiente o deudas vencidas, P(atraso) ≥ 15 %, o alerta temprana media o alta.
- `early_warning.reasons` (nuevo): por qué el nivel es ese, en frases cortas. Si la zona no tiene riesgo pero el récord sí, `early_warning` llega con `risk_months: []` y `max_recommended_term` igual al plazo.

**En la interfaz:** paso 2 con "Centrales de riesgo" (calificación SBS y deudas vencidas); paso 3 con "Eventos que afectarán el negocio" (agregar y quitar). Arriba de los resultados, el semáforo con la frase y la cuota, y un selector **Simple | Completo** (Simple por defecto para el asesor, Completo para el gerente): en Simple se ocultan el ciclo y los cronogramas (gráficos y escenarios) y quedan el plan B y el sustento.

## 2026-12-04: Campañas, meta en soles y cobranza prioritaria en la planificación

**Nuevo: el frontend ya está adaptado** (`src/features/planning/`). Viene de la entrevista con el mentor: las metas se mantienen en campañas como Navidad o Fiestas Patrias, la cobranza pesa más en las zonas afectadas y les importa la calidad de la cartera.

**`GET /planning/zones`**, cuatro campos nuevos por fila (los demás siguen igual):

| Campo | Qué es |
| --- | --- |
| `campaign` | Campaña comercial del mes que aplica a la zona (`"Navidad"`, `"Fiestas Patrias"`, `"Día de la Madre"`, `"Campaña escolar"`) o `null` |
| `target_reason` | Por qué la meta queda así: `"Se mantiene por Navidad"`, `"Baja por lluvias"`, `"Baja por lluvias fuertes, aun en Navidad"`… |
| `base_lending_target` | Meta base mensual en soles (colocación media de la zona en los últimos 12 meses de la cartera), o `null` |
| `suggested_lending_target` | `base_lending_target × lending_target_factor`, o `null` sin base: el frontend la calcula con la meta base que ingrese el gerente |

- **Cambia `lending_target_factor`:** en un mes de campaña de la zona no baja de 0.8, salvo riesgo climático muy alto (0.7 o más).
- `api.planningZones({ start, months })`: el gerente elige el mes de inicio y el horizonte (6, 12 o 24 meses).

**`GET /planning/collection?zone_id=…&month=YYYY-MM&limit=50`** (solo gerentes: 403 para el asesor; 404 zona desconocida o fuera de la región del gerente):

- `loans`: créditos de la zona con cuota en el mes, del más urgente al menos urgente: `loan_ref` (referencia anónima, sin nombres, DNI ni RUC), `business_type`, `balance`, `installment`, `expected_surplus`, `p_shortfall` (probabilidad de que la cuota no alcance), `payment_pressure` (cuota / excedente; tope 10), `action` (`offer_plan_b`, `visit`, `call_before_due`) y `reason`.
- Además: `zone_risk`, `n_loans`, `total_balance`, `enfen_status` y `notices`.
- En la interfaz: panel **Cobranza prioritaria** al elegir zona y mes, o al tocar una celda del mapa de calor.

## 2026-12-04: Historial de evaluaciones y gerente regional

**Nuevo: el frontend ya está adaptado** (`src/features/history/`, `src/features/auth/RegionNotice.tsx`).

**Historial.** Dos endpoints nuevos con la misma regla de propiedad que el plan B (asesor: las suyas; gerente: todas; gerente regional: las de su región; ajena → 404; sin base → 503):

| Endpoint | Qué devuelve |
| --- | --- |
| `GET /evaluations?limit=20&offset=0&zone_id=&business_type_id=` | `EvaluationListResponse`: `items` (de la más reciente a la más antigua), `limit`, `offset`, `next_offset` (null en la última página) y `region` (a la que se limita la lista, o null) |
| `GET /evaluations/{id}` | `EvaluationDetailResponse`: `summary`, `request` (`ScheduleRequest`), `response` (`SchedulesResponse`) y `notices` |

- Cada fila (`EvaluationSummaryModel`): `id`, `created_at`, `advisor_id`, `business_type` y `business_type_name`, `zone`, `zone_name`, `region`, `amount`, `term_months`, `recommended_kind` (`seasonal_plan_b` si hay oferta de plan B; si no, `seasonal`), `p_late_weighted` de ese cronograma, `plan_b_status`, `has_plan_b_offer` y `demo_data`.
- Si una evaluación se guardó con una versión anterior del contrato que ya no se puede leer, `request` y `response` llegan en null y `notices` lo explica; el resumen sí llega.
- En la interfaz: módulo **Evaluaciones** en el menú (los dos roles; "Mis evaluaciones" para el asesor). Al abrir una se reutilizan los componentes de `features/evaluation` (resumen con semáforo `AdvisorSummaryCard`, alerta temprana con sus razones, ciclo, cronogramas, plan B y sustento) y se muestran las centrales de riesgo y los eventos esperados que registró el asesor; se puede seguir el plan B. Después de calcular en Evaluar, el id queda en la URL (`?evaluation=<id>`): al recargar, se abre esa evaluación en el historial.

**Gerente regional.** Columna nueva `perfiles.region` (migración `20261204000008_perfiles_region`): null ve todas las regiones (gerente de negocios); con un valor de `zones.region` (p. ej. `La Libertad`), la API limita a esa región:

- `GET /planning/zones` y `GET /planning/collection`: solo las zonas de su región; pedir una zona de otra región → 404.
- `POST /portfolio/simulation`: solo los clientes de su región (las zonas de otra región que se pidan no se cuentan).
- `GET /exposure`: solo las zonas de su región, y el % de cartera expuesta se calcula sobre la cartera de la región.
- En las tres, `notices` agrega "Solo se muestran las zonas de tu región: …" (exposición no tiene `notices`).
- El frontend lee `region` de `perfiles` (junto al rol), la muestra en el menú del usuario y pone un aviso discreto "Viendo solo <región>" en Evaluaciones, Planificar, Cartera y Exposición.
- Nadie cambia su propio rol ni su región: el usuario solo puede actualizar `nombre` y `agencia` de su perfil. La región la asigna el equipo en Supabase y se nota en la API a los 5 minutos como mucho (caché del rol).

## 2026-12-04: Dos roles: asesor y gerente

**Informativo: el frontend ya está adaptado** (`src/features/auth/`). Las entrevistas describen dos usuarios, así que `perfiles.rol` pasa de cuatro valores a dos (migración `20261204000007_roles_asesor_gerente`):

| Antes | Ahora | Permisos |
| --- | --- | --- |
| `analista` | `asesor` | Los mismos |
| `supervisor`, `gerente_negocios`, `gerente_regional` | `gerente` | Los mismos (ya eran iguales entre sí) |

- **Nadie pierde acceso:** la migración convierte los perfiles que ya existen. Un usuario nuevo entra como `asesor`.
- **Compatibilidad:** la API y el frontend también entienden los nombres viejos, por si una base todavía no tiene la migración.
- **Etiquetas en la interfaz:** "Asesor de negocios" y "Gerente".
- **403** de las vistas de gerencia: el `detail` dice "Tu rol (asesor) no tiene acceso: es para gerente.".

## 2026-12-04: El sustento del comité se reutiliza (más rápido)

**Tipo:** Informativo. No cambia ningún campo ni ninguna cifra; no hay nada que adaptar.

- `POST /schedules/committee-report` ya **no recalcula el motor** si antes se llamó a `POST /schedules` con la misma solicitud, y la misma solicitud con el mismo cronograma elegido y el mismo ENFEN devuelve **el mismo sustento guardado** sin volver a llamar al LLM (la caché es del servidor, de 128 entradas, y se vacía con `PUT /enfen/status`). Si el LLM falla y sale la plantilla, esa respuesta **no** se guarda: un reintento vuelve a probar el LLM.
- Los tiempos del motor no cambian: `POST /schedules` tarda unos 20-50 ms (hasta ~120 ms en casos con muchos pasos del optimizador); lo lento del análisis es el LLM del sustento.
- En el frontend (`CommitteeNote`), el sustento ya se pedía aparte y sin bloquear los cronogramas; ahora además recuerda lo pedido por solicitud y cronograma (8 entradas): volver a un cronograma ya visto no repite la llamada, y el doble montaje de React en desarrollo tampoco.

## 2026-12-04: Impacto confirmado por lluvia (informativo)

**Tipo:** Nuevo. Todos los campos son opcionales: lo que ya existe sigue igual y **no rompe nada**. No cambia ninguna cuota, P(atraso), presión de pago ni la regla de oferta del plan B.

Con la lluvia de la temporada en curso (CHIRPS v3.0, satélite) frente a lo normal 1991-2020, el backend dice si una zona ya tiene **impacto confirmado por lluvia**: al cierre de febrero, marzo o abril, la lluvia acumulada desde enero llegó a **2.0 veces lo normal** (costa árida) o **1.75 veces** (el resto). Es una señal para priorizar el contacto del asesor: el plan B sigue habilitándose con el aviso del ENFEN y se aplica **solo si el cliente lo acepta**.

**Qué hay de nuevo**

- `POST /schedules`: en el cronograma con plan B (`schedules[2].plan_b`), campo **`rain_confirmation`** (objeto o `null`; `null` si no hay dato de la temporada o si no se ofrece plan B):

  | Campo | Tipo | Qué es |
  | --- | --- | --- |
  | `season` | texto | Temporada de noviembre a abril, p. ej. `"2026-2027"` |
  | `last_month` | `YYYY-MM` | Último mes con dato |
  | `season_ratio_to_date` | número ≥ 0 | Lluvia desde noviembre ÷ lo normal (1.0 = normal) |
  | `cumulative_ratio` | número ≥ 0 o `null` | Lo mismo desde enero; `null` antes de enero |
  | `threshold` | número | 2.0 costa árida, 1.75 el resto |
  | `confirmed` | booleano | `true` = impacto confirmado por lluvia |
  | `confirmed_month` | `YYYY-MM` o `null` | Primer cierre que llegó al umbral |
  | `product` | `"final"` o `"preliminary"` | CHIRPS del último mes; el preliminar puede cambiar un poco |
  | `arid_coast` | booleano | En la costa árida CHIRPS subestima el cociente: es una señal relativa |

  Con `confirmed: true`, `notices` agrega un aviso ("Impacto confirmado por lluvia en la zona…"). Como `plan_b` se reenvía en `/schedules/explanation`, el campo viaja con él (opcional, estricto en tipos).
- `GET /planning/zones`: campo **`rain_confirmations`** en la respuesta, un objeto `zona → mismo objeto de arriba` (solo las zonas con dato; `{}` si no hay). `rows` no cambia (el riesgo y las metas siguen igual).
- `POST /schedules/committee-report`: el `text` agrega una frase con la lluvia de la temporada y `sources` suma CHIRPS cuando hay dato.

**Qué hacer**

- En planificación, marcar las zonas con `confirmed: true` ("Impacto confirmado por lluvia") y, si se quiere, ordenar el contacto de los clientes con plan B en esas zonas primero. Con `confirmed: false`, mostrar el avance (`cumulative_ratio` frente a `threshold`), sin alarma.
- En la tarjeta del plan B, mostrar la confirmación como dato de apoyo, **sin presentarla como requisito ni como activación automática**.
- Hoy (diciembre de 2026) solo hay noviembre, así que todas las zonas salen sin confirmar: la medida empieza en enero.

## 2026-12-04: Presión de pago junto a P(atraso)

**Tipo:** Nuevo. Lo que ya existe sigue igual.

`P(atraso)` (`p_late`) cuenta la caja acumulada: supone que el hogar ahorra todo el excedente de los meses buenos. Es la métrica conservadora, pero el cliente real no guarda, así que se agrega la **presión de pago**: la probabilidad de que en alguna cuota del plazo la cuota supere el excedente **de ese mes**, sin ahorro previo. Es el riesgo de tener que "ruletear" (pedir prestado en otra entidad para pagar un mes flojo).

**Qué hay de nuevo**

- `POST /schedules`, en cada elemento de `schedules[]`: `p_payment_pressure` (objeto escenario → probabilidad, igual que `p_late`) y `p_payment_pressure_weighted` (número entre 0 y 1). Si el frontend reenvía un cronograma (`/schedules/explanation`, `/schedules/committee-report`), los campos son opcionales.
- `POST /portfolio/simulation`, en cada elemento de `results[]`: `pct_payment_pressure` (0 a 1), la presión de pago media de los clientes en el escenario pedido.

**Qué hacer**

- Mostrar la presión de pago **junto a P(atraso)**, en la misma tarjeta o fila, con una etiqueta como "Presión de pago: probabilidad de que alguna cuota supere lo que el negocio deja ese mes". No reemplaza a P(atraso): la demo enseña los dos.
- Con los datos reales, el estacional tiene menos presión de pago que el fijo, aunque con P(atraso) por caja acumulada el fijo a veces salga mejor. No hay que ocultar esa diferencia: se explica con el ahorro.
- El sustento para el comité (`/schedules/committee-report`) ya compara también la presión de pago.

**Cambio de comportamiento del plan B:** `plan_b` (y el cronograma `seasonal_plan_b`) se ofrece ahora si baja la presión de pago en Niño fuerte (`p_payment_pressure.strong_nino` estrictamente menor que la del estacional), no si baja P(atraso). **La P(atraso) del plan B puede subir** frente al estacional: mostrar ambos indicadores del cronograma `seasonal_plan_b` junto a los del `seasonal`, para que el asesor vea que el plan B baja la presión de pago pero puede subir P(atraso). Con los casos reales, la panadería y las confecciones reciben plan B; si no se ofrece, viene `plan_b: null` y un aviso en `notices`.

---

## 2026-12-04: `evaluation_month` en el perfil

**Nuevo.** Decisión 1 de la [entrevista sobre el ciclo del negocio](entrevista-ciclo-negocio.md#3-decisiones-y-cambios): lo que el cliente dice vender hoy es el ingreso de **un mes concreto** del ciclo, no el promedio. El perfil tiene un campo opcional nuevo.

- **Campo:** `evaluation_month` (entero de 1 a 12, o `null`; por defecto, `null`) dentro del perfil. Está en el cuerpo de `POST /schedules` y de `POST /schedules/committee-report`, y en la salida de `POST /profile` (el asistente lo llena cuando el cliente solo dice lo que vende ahora o en un mes concreto).
- **Qué significa:** el mes del año al que corresponde `typical_monthly_income` (el que evaluó el asesor). El motor ubica el ingreso en ese punto de la temporada del cliente en lugar de tomarlo como promedio.
- **Sin el campo todo sigue igual:** con `null` u omitido, `typical_monthly_income` es el ingreso promedio de los meses con ingreso, como hasta ahora. No rompe nada.
- **Recomendado:** cuando el formulario pida el ingreso **del mes evaluado** (no un mes típico), mandar el mes actual en `evaluation_month`. Un campo "mes del ingreso", con el mes actual por defecto, basta.
- **Validación:** no puede ser un mes de `no_income_months` (**422**: el ingreso evaluado tiene que ser de un mes con ingreso).
- **`cycle`:** si hay `evaluation_month`, el ciclo de la respuesta arranca en la ocurrencia más reciente de ese mes que no pase de hoy (hoy diciembre de 2026: el mes 11 es noviembre de 2026 y el 12, diciembre de 2026). Sin él, arranca hoy.
- **Sustento para el comité:** el texto dice "ingreso evaluado en <mes>" en lugar de "ingreso típico".

## 2026-12-04: La temporada considera la zona y el rubro proveedor

**Informativo.** Cambian los números de las respuestas, no la forma. **No requiere cambios en el frontend.**

- **Zona:** en las zonas confiables cuya actividad principal es agrícola, agroexportadora, pesquera o pecuaria, la temporada del cliente mezcla la del giro con la de esa actividad (con un peso de hasta 50 %). Cambian `schedules`, `cycle` y la capacidad del sustento. El sustento lo menciona en `sources` cuando aplica.
- **Rubro proveedor:** el golpe climático de cada escenario considera también el del rubro proveedor del giro (p. ej. la panadería depende del trigo y del transporte), con un peso de 50 %. Sube la P(atraso) en Niño de los giros cuyo proveedor es más vulnerable. El sustento lo menciona en `sources`.
- Evitar textos fijos que describan la temporada solo como la del giro.

## 2026-12-03: Validaciones más estrictas en las entradas

**Acción requerida.** La API ahora rechaza con **422** entradas que antes dejaba pasar (o que terminaban en un 500). Las reglas están en el OpenAPI (`/docs`); si el formulario las valida antes de enviar, el asesor ve el error en el campo y no un 422.

- **Tipos estrictos, sin conversiones:** los números van como números y los textos como textos. `"15000"` (texto) ya no vale como monto, ni `true` como 1, ni `12.5` como plazo (`12.0` sí). **Revisar los formularios que mandan el valor del `<input>` sin convertirlo con `Number(...)`.**
- **Montos mensuales del perfil** (`typical_monthly_income`, `fixed_expenses`, `other_household_income`, `other_debt_payments`) y `affordable_installment` de `/restructuring/simulation`: de 0 a **10 000 000**. `typical_monthly_income` sigue debiendo ser mayor que 0. Ningún número puede ser `NaN` ni infinito.
- **Meses del perfil** (`strong_months`, `weak_months`, `no_income_months`): enteros de 1 a 12, **sin repetir** en cada lista.
  - Un mes **fuerte no puede estar también en `weak_months` ni en `no_income_months`** (antes solo se revisaba fuerte y flojo).
  - Un mes flojo y sin ingreso a la vez sí se acepta: cuenta como sin ingreso.
  - `no_income_months` tiene como máximo **11 meses**: al menos un mes del año debe tener ingreso.
- **`start_month`** (`/schedules`, `/schedules/committee-report`, `/restructuring/simulation`) y el parámetro **`start`** de `GET /planning/zones`: de **`2000-01` a `2099-12`**. Antes, `0000-01` o `9999-12` daban 500.
- **Ids de giro y zona** (`business_type`, `zone`, `zones` de la cartera, `zone` de `/planning/zones`): solo minúsculas, dígitos y `_`, hasta 64 caracteres (como los de `/catalogs`). Los ids del catálogo ya cumplen; esto solo afecta a valores escritos a mano.
- **`POST /profile`:** `conversation` de **20 a 20 000 caracteres** (igual que antes), y ahora con al menos 20 que no sean espacios ni saltos de línea.
- **`POST /schedules/explanation`:** el cronograma que se devuelve debe tener **de 1 a 60 cuotas**; en el plan B, `trigger` hasta 300 caracteres y cada lista de meses hasta 60. Mandar el cronograma tal como llegó de `POST /schedules` sigue funcionando.
- **`POST /portfolio/simulation`:** `zones` sin repetir y como máximo **200**.
- **Cuerpo de cualquier petición:** hasta **256 KiB**; más que eso responde **413**.
- **Errores documentados:** cada endpoint lista en el OpenAPI sus respuestas de error con la forma `{"detail": "mensaje en español"}` (`ErrorResponse`): 400 (cuerpo ilegible), 401, 403 (vistas de gerencia), 404, 409 (plan B), 413 y 503. En los endpoints que llaman al motor, el **422** (`UnprocessableResponse`) trae en `detail` **o una lista** (errores de validación de FastAPI, como siempre) **o un texto** (el motor rechaza la entrada, p. ej. giro fuera del catálogo): mostrar el texto tal cual si `detail` es un string.

## 2026-12-03: P(atraso) con ahorro acumulado

**Informativo.** `p_late` conserva su forma por escenario; cambia su significado: cuenta trayectorias con caja acumulada (excedentes menos cuotas, sin ahorro inicial) menor que −1e-9 en algún mes con cuota positiva. El ahorro de los meses buenos paga los meses flojos. La gracia total no cuenta como atraso, pero su déficit se arrastra.

- Los valores bajan en general; pueden subir si había déficits en gracia que antes se ignoraban. También cambia `p_late_weighted` y pueden cambiar las ofertas de plan B al evaluarse con esta métrica.
- **No requiere cambios en el frontend.** Evitar textos que definan atraso solo como cuota mayor que el excedente del mes o prometan que el estacional siempre tiene menos riesgo que el fijo.
- Nuevas cifras e historias en [casos de demo](backend/casos-demo.md).

## 2026-12-03: Sustento para el comité de créditos

**Nuevo.** Decisión 4 de la [entrevista sobre el ciclo del negocio](entrevista-ciclo-negocio.md): el asesor lleva la propuesta al comité, y si el cronograma no es una cuota igual cada mes, tiene que explicar por qué. Este sustento tiene más prioridad que la explicación para el cliente.

- **Endpoint nuevo:** `POST /api/v1/schedules/committee-report`. El cuerpo es **el mismo de `POST /schedules`**, más `chosen_schedule` (`fixed`, `seasonal` o `seasonal_plan_b`; por defecto, `seasonal`): el cronograma que el asesor propone.
- **Respuesta:**
  ```json
  {
    "text": "Giro: Panadería y pastelería, en El Porvenir (Trujillo). …\n\nSe propone un crédito de S/ 8,000.00 …\n\nFrente a la cuota fija, la probabilidad de atraso baja de 36% a 21% …",
    "origin": "template",
    "chosen_schedule": "seasonal_plan_b",
    "cycle": { "…": "igual que en POST /schedules" },
    "capacity": [
      {"month": "2026-12", "expected_surplus": 3475.79, "max_installment": 2085.47, "installment": 1661.68, "phase": "peak"}
    ],
    "zone_main_activity": "Construcción e inmobiliaria (28% de las empresas con giro identificado en el padrón SUNAT)",
    "sources": ["Padrón reducido RUC de SUNAT, agregado por zona y giro …", "…"]
  }
  ```
- **`text`** son 2 a 4 párrafos, separados por `\n\n`: el negocio y su zona con las fuentes, la fase del ciclo, la cuota máxima de cada mes y la comparación con la cuota fija (P(atraso), VP para la Caja y recuperación). Con LLM, `origin: "llm"`; sin LLM o si falla, sale de una plantilla (`origin: "template"`). **Nunca falla por el LLM.**
- **`capacity`** sirve para una tabla o un gráfico de barras: por mes, la cuota máxima (`max_installment`) frente a la cuota propuesta (`installment`), coloreada por `phase`.
- **`zone_main_activity`** es `null` cuando la zona tiene menos de 30 empresas identificadas en el padrón.
- **Para mostrar:** una vista **“Sustento para el comité”** desde la pantalla de los cronogramas, con el texto (copiable o imprimible), la tabla de `capacity` y las fuentes al pie. Es una herramienta del asesor: no mostrarla en lo que se enseña al cliente.
- Tarda lo mismo que `POST /schedules` y, con LLM, unos segundos más: mostrar un indicador de carga.

## 2026-12-03: Fase del ciclo en `POST /schedules`

**Nuevo.** De la [entrevista sobre el ciclo del negocio](entrevista-ciclo-negocio.md) (decisión 2): el asesor tiene que ver en qué parte de su ciclo está el cliente hoy y hacia dónde va.

- La respuesta de `POST /schedules` trae el campo **`cycle`**; el resto no cambia:
  ```json
  "cycle": {
    "evaluation_month": "2026-12",
    "current_phase": "peak",
    "amplitude": 0.41,
    "months": [
      {"month": "2026-12", "factor": 1.15, "phase": "peak", "relative_to_evaluation": 1.0},
      {"month": "2027-01", "factor": 1.16, "phase": "peak", "relative_to_evaluation": 1.01},
      "… 12 meses desde el de la evaluación"
    ]
  }
  ```
- **`phase`** puede ser `rising`, `peak`, `falling`, `valley` o `flat`. En pantalla: creciente, cima, declive, valle y parejo (el negocio casi no tiene temporada).
- **`relative_to_evaluation`** es el ingreso esperado de ese mes dividido por el de hoy. Si hoy el cliente puede pagar S/ 700, en un mes con 1.5 podría pagar unos S/ 1,050. Es `null` si hoy el cliente no tiene ingreso, por ejemplo en la siembra.
- **Para dibujar:** una curva de 12 meses con `factor` (o `relative_to_evaluation`), coloreada por `phase` y con el mes de hoy marcado, junto al cronograma estacional. Así se ve que las cuotas altas caen en la cima.
- **La forma puede cambiar** cuando Matías decida anclar el ingreso al mes de la evaluación (`evaluation_month` en el perfil, todavía en discusión). Si cambia, sale un aviso nuevo.

## 2026-12-03: Acción `revert` en el plan B

**Nuevo.** De la [entrevista sobre el ciclo del negocio](entrevista-ciclo-negocio.md) (decisión 8): en la pandemia, los clientes que no querían la reprogramación llamaban al asesor y él la revertía.

- **Estado nuevo:** `reverted`. **Acción nueva:** `revert`, que solo vale desde `confirmed`: el plan B ya se aplicó y el cliente pide volver al cronograma original.
- Con el plan B confirmado, `allowed_actions` ahora trae `["revert"]` (antes, `[]`). Mostrar el botón **"Revertir a pedido del cliente"** y pedir el motivo en `note` (por ejemplo, "Cliente prefiere seguir pagando igual").
- `reverted` es final: `allowed_actions` vuelve vacío.
- Si el `status` se muestra con un texto o un color por estado, agregar `reverted` ("revertido").
- Desde cualquier otro estado, `revert` responde **409**, como las demás transiciones inválidas.

## 2026-12-03: La API pide sesión de Supabase Auth

**Acción requerida.** Commit `a4f48a1`.

- **Todo `/api/v1` pide el token** de la sesión de Supabase Auth en cada petición:
  ```ts
  const { data: { session } } = await supabase.auth.getSession();
  fetch(`${import.meta.env.VITE_API_URL}/schedules`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session?.access_token}`,
    },
    body: JSON.stringify(payload),
  });
  ```
  Conviene ponerlo una sola vez en el cliente de `src/api/`, no en cada llamada.
- **Respuestas nuevas:**

  | Código | Cuándo | Qué mostrar |
  | --- | --- | --- |
  | 401 | Sin token, o vencido o inválido | Volver al inicio de sesión (o refrescar la sesión y reintentar una vez) |
  | 403 | El rol del usuario no tiene acceso | "Esta vista es para gerentes"; el `detail` trae el mensaje en español |
  | 503 | La API no puede verificar la sesión (Supabase no responde) | Reintentar en un momento |

- **Roles** (columna `rol` de `public.perfiles`):

  | Rol | Puede |
  | --- | --- |
  | `asesor` | Evaluar clientes (`/profile`, `/schedules`, `/schedules/explanation`, `/restructuring/simulation`), los catálogos, el estado ENFEN y el mapa; el plan B **solo de sus evaluaciones** |
  | `gerente` | Además: `GET /planning/zones`, `POST /portfolio/simulation`, `PUT /enfen/status` y las evaluaciones de todos |

  (Roles vigentes desde el 04/12/2026; ver [Dos roles: asesor y gerente](#2026-12-04-dos-roles-asesor-y-gerente).)

  - **Ocultar** en el menú lo que el rol no puede usar. El rol se lee de `perfiles` con el cliente de Supabase (cada usuario puede leer su propio perfil). La API igual lo vuelve a verificar.
  - Un usuario nuevo entra como `asesor`. Para probar las vistas de gerencia, pedir a JuanDiego que cambie el rol de tu usuario en `perfiles`.
- **Evaluaciones ajenas:** `GET` y `POST /evaluations/{id}/plan-b` de una evaluación de otro asesor responden **404**, igual que si no existiera.
- **`changed_by`** en el historial del plan B ahora trae el id del usuario que hizo el cambio.
- **CORS:** la API acepta solo las cabeceras `Authorization` y `Content-Type`.
- **`/health` y `/docs` no piden sesión.**
- **En local, sin iniciar sesión:** agregar `AUTH_REQUIRED=false` al `.env` de la raíz y reiniciar la API. **Nunca en el VPS.**

## 2026-12-03: Los giros y las zonas son los reales

**Acción requerida.** Commits `81ac7d0`, `b1287a2`.

- `GET /catalogs/business-types` y `GET /catalogs/zones` ya devuelven el **catálogo real**: 27 giros del padrón SUNAT y 84 zonas, que son los distritos de La Libertad.
- **Los ids cambiaron** frente a los de demostración. Por ejemplo, el Cercado ahora es `trujillo`, no `trujillo_cercado`. **No escribir ids a mano:** cargar siempre los selectores desde `/catalogs`.
- Solo si la API no encuentra ni los datos procesados ni su copia de respaldo (`backend/data/fallback/`), vuelve al catálogo de demostración y lo avisa en `notices`.
- Para probar la pantalla con casos que ya funcionan, `backend/data/demo/cases.json` trae 5 entradas listas para `POST /schedules`, con lo que hay que mostrar de cada una ([casos de demo](backend/casos-demo.md#casos-con-los-datos-reales-api)).

## 2026-12-03: Flujo del plan B y `evaluation_id`

**Nuevo.** Commit `5063b45`.

- **`POST /schedules`** devuelve `evaluation_id` (UUID). Es `null` si la API trabaja sin base de datos.
- **`GET /evaluations/{evaluation_id}/plan-b`** devuelve el estado del plan B:
  - `status`: `not_offered`, `offered`, `accepted`, `rejected`, `confirmed` o `reverted` (ver el aviso de `revert`).
  - `allowed_actions`: los botones que hay que mostrar.
  - `over_indebtedness_reminder`: el texto que hay que mostrar antes de confirmar.
  - `history`: el historial de cambios.
- **`POST /evaluations/{evaluation_id}/plan-b`** recibe `{"action": "offer" | "accept" | "reject" | "confirm", "note": "..."}`.
  - **Usar `allowed_actions` para habilitar los botones**, sin repetir las reglas en el frontend.
  - Si la acción no corresponde al estado actual, responde **409**.
  - Si la evaluación no existe (o es de otro asesor), responde **404**.
  - Sin base de datos, responde **503**.
- **El plan B nunca se aplica solo.** El asesor lo ofrece (`offer`), el cliente acepta o rechaza, y el asesor confirma después de revisar el sobreendeudamiento. La interfaz no debe decir que "se activa automáticamente".

## 2026-12-03: `POST /profile`: 503 si el LLM falla

**Acción requerida.** Commit `0b3da4d`.

- Si el LLM está configurado y responde, el perfil viene con `origin: "llm"`.
- Sin LLM, la API devuelve un perfil de ejemplo con `origin: "demo"`. Mostrar que es un ejemplo.
- Si el LLM falla o tarda más de 15 s, responde **503** con un mensaje en español. **Mostrar el formulario manual** del perfil con ese mensaje, nunca un error genérico.
- `POST /schedules/explanation` nunca falla por el LLM: si falla, usa una plantilla y lo indica en `origin: "template"`.

## 2026-12-03: `other_debt_payments` en el perfil

**Acción requerida.** Del experto financiero.

- El perfil del cliente (`profile` en `POST /schedules`, y la respuesta de `POST /profile`) tiene el campo **`other_debt_payments`**: lo que el cliente paga al mes por créditos en **otras entidades**, en soles. Si no tiene, `0`.
- Agregarlo al formulario manual del perfil, junto a los gastos fijos y los otros ingresos del hogar.

## 2026-12-03: Simulador de reprogramación y refinanciamiento

**Nuevo.** Commit `7741718`.

- **`POST /restructuring/simulation`**, para créditos que **ya existen**. Compara reprogramar (`reschedule`) y refinanciar (`refinance`), para el cliente y para la Caja.
- Solo simula: no cambia ningún crédito. Los campos están en `/docs`.

## 2026-12-03: Cartera, planificación y exposición con datos reales

**Informativo.**

- `POST /portfolio/simulation` y `GET /planning/zones` usan una **cartera sintética de 600 créditos** guardada en Supabase, sobre el catálogo real. El primer aviso de `notices` dice de dónde salió; mostrarlo, porque es sintética.
- `POST /portfolio/simulation` tarda unos **2–3 s**: mostrar un indicador de carga.
- `GET /exposure` devuelve **un punto por distrito** (`geometry.type: "Point"`), no polígonos. Si después se cambia a polígonos, saldrá un aviso aquí.
- Los datos de riesgo cambiaron (exposición de CENEPRED y lluvia de CHIRPS), así que los números de la planificación y de la alerta temprana no son los de las capturas anteriores.
