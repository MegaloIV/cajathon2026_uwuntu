# Revisión y pendientes · 03/12/2026

Revisión del backend hecha por JuanDiego sobre `main` en `358f187`, con los cambios de la rama
**`fix/robustez-motor`**. Dice qué se hizo, qué se corrigió, qué falta y qué hay que revisar antes
del ensayo.

**Resumen en una línea:** el motor ya no devuelve NaN ni revienta con entradas imposibles, y el
equipo en Windows pasa de 3 tests rojos a 0; sigue abierta la decisión sobre la historia del
cronograma estacional, que está medida y **no se arregla con código**.

---

## 1. Lo que se hizo en esta rama

| Commit | Qué toca |
| --- | --- |
| `bc29b08` `fix(test)` | UTF-8 al escribir el comunicado ENFEN en `tests/datasets/test_enfen_status.py` |
| `0fdcc1d` `fix(motor)` | Seis guardas en `domain/` + `tests/domain/test_robustness.py` (21 tests) + documentos |
| `c2d936a` `fix(datos)` | Separador de ruta en el aviso de tabla ilegible (`datasets/context.py`) |

10 archivos, +217 / −16. Sin cambios en `schemas/` ni en `contract.py`: **el contrato con el
frontend no se toca**, así que no hace falta aviso en [avisos-frontend.md](avisos-frontend.md).

En `backend/tests/domain/test_robustness.py` está el caso mínimo de cada hallazgo, para que se vea
qué se rechaza y por qué.

---

## 2. Lo que se corrigió

### 2.1 Seis guardas del motor

Son los [hallazgos de los tests adversariales](backend/matias.md#hallazgos-de-los-tests-adversariales-03122026).
La API y los cargadores ya frenaban estas entradas, pero el motor también se usa desde un notebook
y desde los scripts, así que ahora se protege solo.

| Hallazgo | Qué hace ahora |
| --- | --- |
| `base_probabilities["normal"] = nan` daba las 4 probabilidades en NaN; `heavy_rains = -0.5`, probabilidades negativas | `scenarios.py` rechaza probabilidades base no finitas o negativas **antes** de normalizar |
| Estacionalidad `[nan, 1.0 × 11]` daba 12 NaN; `[-5.0, 2.0 × 11]`, un factor de −2.5 | `season.py` exige 12 factores finitos, no negativos y de promedio positivo |
| `typical_monthly_income=inf` lanzaba el `ValueError` interno de SciPy; `nan` devolvía cronogramas sin aviso | `engine._validate` exige monto, TEA e importes del perfil finitos y no negativos |
| Perfiles imposibles pasaban sin error | `engine._validate` rechaza los 12 meses sin ingreso y un mes declarado **fuerte y sin ingreso a la vez** |
| `months_in_term(date(9999, 12, 1), 3)` daba `['9999-12', '10000-01', '10000-02']` | `season.py` rechaza un plazo que pase del año 9999, y uno no positivo |
| `simulate_restructuring` informaba `regular_installment=10 000 000` y cobraba 10 253.24 | `restructuring._build` informa una cuota que el cliente **realmente paga** |

### 2.2 Dos fallos que solo se veían en Windows

Los dos tenían CI verde, así que nadie los había visto: fallan en la máquina del equipo, no en el
servidor.

- **`test_reads_the_saved_enfen_bulletin`**: el test escribía el JSON con `write_text()` sin
  `encoding`, así que en Windows usaba cp1252 y el `°` de *"Comunicado Oficial ENFEN N.° 21-2026"*
  salía como `0xb0`. `read_fallback_status` lee UTF-8 y fallaba con `UnicodeDecodeError`.
- **`test_corrupt_processed_table_falls_back_to_the_versioned_copy`**: el aviso se armaba con la
  ruta relativa, que en Windows sale con barra invertida, así que el mensaje decía
  `processed\zones.parquet` en Windows y `processed/zones.parquet` en Linux. **Ese texto se le
  muestra al usuario en `notices`**, así que ahora va en formato POSIX en cualquier plataforma.

### 2.3 Un perfil contradictorio dentro de los tests del motor

La guarda de perfiles imposibles encontró un caso en `tests/domain/test_plan_b.py`: el test
agrícola reusaba el perfil del zapatero —que declara **enero, febrero, marzo y diciembre como meses
fuertes**— y le ponía **enero y febrero como meses sin ingreso**. Un mes no puede ser las dos cosas.
Se quitó el solape en el fixture.

---

## 3. Lo que se midió y **no** se pudo arreglar

### La historia del cronograma estacional

Era el pendiente urgente; la decisión está al final de esta sección. Desde el commit `fa3a81a`, `p_late` cuenta trayectorias con **caja
acumulada** negativa en vez de comparar la cuota contra el excedente del mes. Eso supone que el
hogar guarda el 100 % del excedente, para siempre y sin fugas. Consecuencias, ya documentadas por
Jeffry: **el fijo atrasa menos que el estacional en 4 de los 5 casos reales**, y **ningún caso real
tiene un plan B que baje el atraso en Niño fuerte al menos 0.01**.

Se probaron las dos salidas que proponía el documento. **Ninguna sirve:**

| Intento | Resultado |
| --- | --- |
| **Acotar la caja acumulada en el optimizador**, añadiendo `Σ_{τ≤t} c_τ + s ≤ cuantil_ε(caja_t)` al programa lineal | El LP la acepta, pero los dos `xfail` siguen fallando. Con ahorro perfecto, **cualquier** cronograma que siga la temporada acumula menos colchón que uno plano: el fijo gana por construcción y ninguna restricción lo cambia |
| **Factor de retención ρ en `p_late`**, con el hogar conservando solo una fracción del excedente | Con ρ = 0 se recupera la métrica anterior y el estacional gana o empata. Con **ρ ≥ 0.3 todo empata en 0.005**. Con cualquier ahorro significativo los dos cronogramas son igual de seguros |

El intento del optimizador se revirtió para no dejar complejidad que no resuelve nada.

**Lo que dice la medición, y es el dato que importa:** P(atraso) en el escenario normal va de
**0.005 a 0.04**. Ahí no hay riesgo que reducir con ningún cronograma. La ventaja del estacional, si
existe, está en los escenarios de Niño y en otros indicadores —cuota contra capacidad mes a mes, VP
para la Caja, tiempo de recuperación—, **no en P(atraso) del escenario normal**.

**Decisión del equipo (04/12/2026):** se mantiene `p_late` tal cual, como métrica conservadora, y se agrega la **presión de pago** (`p_payment_pressure`, por escenario y ponderada): la probabilidad de que alguna cuota supere el excedente **de ese mes**, sin ahorro previo. Es el riesgo de tener que "ruletear" (pedir prestado en otra entidad para pagar un mes flojo), y el mentor advirtió que el cliente no guarda. La demo muestra los dos indicadores. Con los 5 casos reales, el estacional tiene menos presión de pago que el fijo en todos (tabla en [casos de demo](backend/casos-demo.md)), así que los `xfail` de `SEASONAL_NOT_SAFER` se quitaron. Un test aparte deja documentado, sin `xfail`, que `p_late` por caja acumulada favorece al fijo.

**Plan B:** la regla es "se ofrece si baja la presión de pago en Niño fuerte"; la subida de `p_late` no lo impide pero queda a la vista (y el sustento del comité la dice). Con los casos reales se ofrece en la panadería (presión 0.289 → 0.239, `p_late` 0.006 → 0.022) y en las confecciones (0.272 → 0.236, 0.009 → 0.027); en el agricultor y el zapatero no baja la presión. `test_some_real_case_gets_a_meaningful_plan_b` ya no es `xfail`.

---

## 4. Lo que falta

### 4.1 Motor · [matias.md](backend/matias.md): completo

Todos los pendientes de `matias.md` están hechos (04/12/2026). Solo quedan las preguntas abiertas para la Caja (valle y factor por producto), que no son código.

| Pendiente | Tiempo | Qué necesita |
| --- | --- | --- |
| ~~La historia del estacional~~ | decidido 04/12 | Presión de pago junto a `p_late`; ver la sección 3 |
| ~~Propuestas de la entrevista del ciclo del negocio~~ | hecho 04/12 | `evaluation_month` es opcional, así que no rompe al frontend; el peso de la zona solo aplica en zonas agro o pesca |
| ~~Contagio por rubro proveedor~~ | hecho 04/12 | Opción 1 de fuentes-datos-etl.md §2.7: `SUPPLIER_CONTAGION = 0.5` en `cash_flow.py` |
| ~~Modelo bayesiano por giro × zona~~ | hecho 04/12 | Por sector del BCRP (no hay ingreso por zona): temporada y σ del ingreso, [fuentes-datos-etl.md §2.12](backend/fuentes-datos-etl.md#212-modelo-bayesiano-de-la-temporada-y-la-volatilidad-sector_seasonality_bayes-sector_income_volatility) |

### 4.2 API e infraestructura · [jeffry.md](backend/jeffry.md): 1

- **Despliegue en el VPS**: Docker, Compose, `.env` descifrado, catálogo y Caddy con HTTPS.
- ~~**`evaluation_month`** en los esquemas y en el prompt del agente~~: hecho el 04/12/2026.

### 4.3 Frontend: ~~3 de 5 módulos sin pantalla~~ hecho

**Hecho (`4f651f3`, `ab5b71d`):** `modules.ts` declara los 5 módulos y las tres vistas de gerencia (planificación, cartera y exposición) están en `frontend/src/features/`, marcadas `managerOnly`. Lo que sigue es el estado al 03/12, como registro.

El frontend entró a `main` en `e563894`. Tiene pantallas de **evaluación** (12 archivos) y
**reprogramación** (3), con login y `AppShell`. Pero `frontend/src/components/shell/modules.ts`
solo declara dos módulos:

```ts
export type ModuleId = "evaluation" | "restructuring";
```

**Faltan las tres vistas de gerencia**, y sus carpetas están vacías:

| Módulo | Endpoint que lo alimenta | Estado |
| --- | --- | --- |
| Planificación | `GET /api/v1/planning/zones` | carpeta vacía |
| Cartera | `POST /api/v1/portfolio/simulation` | carpeta vacía |
| Exposición | `GET /api/v1/exposure` | carpeta vacía |

Son justo las que el mentor valoró más: *"esto no solamente debería ser para el asesor, sino para
esta planificación de mediano plazo que tienen que hacer los regionales y el gerente de negocios"*.
Y son las únicas que exigen rol de gerencia, así que **son las que prueban que la autenticación por
rol sirve para algo**.

### 4.4 Supabase y autenticación

Hecho: el usuario `admin@uwuntu.pe` existe, confirmado, con `rol = 'gerente'` en
`public.perfiles`; las 7 migraciones están aplicadas y el check de rol tiene los 2 roles (`asesor` y `gerente`, desde el 04/12/2026). El camino
de la API se probó con `AUTH_REQUIRED=true`: 401 sin token, 401 con token mal formado (no 500), y
`/health` abierto.

**Falta un paso, y necesita a una persona:** probar un **200 real con token de gerencia**. Hace
falta la contraseña de `admin@uwuntu.pe`, así que lo tiene que hacer quien la tenga, desde el login
del frontend.

**Antes del ensayo:** darle el rol `gerente` a quien vaya a presentar. Si entra como `asesor`, la
API le responde 403 en planificación y cartera.

```sql
update public.perfiles set rol = 'gerente'
where id = (select id from auth.users where email = 'CORREO')
returning id, nombre, rol;
```

Un `update` sin `returning` dice *"Success. No rows returned"* aunque no haya tocado nada: con
`returning` se ve si encontró la fila. Y el `update` **no crea** el perfil; lo crea el trigger
`on_auth_user_created` cuando se agrega el usuario en Authentication → Users, con **Auto Confirm
User** marcado.

---

## 5. Lo que hay por revisar

1. **Las guardas rechazan perfiles que antes pasaban.** Si algún test, fixture, script o notebook
   arma un perfil con importes negativos, con los 12 meses sin ingreso o con un mes fuerte que
   además es sin ingreso, ahora recibe `ValueError`. En el repo solo había un caso (sección 2.3),
   pero conviene que cada quien revise lo suyo.
2. ~~**`estado.md` quedó desactualizado en dos puntos** por el frontend~~ *(corregido el 04/12/2026)*: dice *"Frontend: solo tiene
   la estructura de carpetas, sin pantallas"*, y eso ya no es cierto para evaluación y
   reprogramación —aunque sí para las tres vistas de gerencia (4.3).
3. **`SURPLUS_ALPHA`.** `.env.equipo` y `config.py` están en **0.40**, la regla del experto
   financiero. Si alguien generó su `.env` antes de `ed3ba32`, tiene 0.60 y su API corre con un
   límite más flojo que el documentado. **Regenerar el `.env` después de cada cambio en
   `.env.equipo`** ([entorno.md](entorno.md)).
4. ~~**Los 5 `xfail` estrictos**~~ *(quitados el 04/12/2026 con la decisión de la sección 3; ya no queda ningún `xfail` en el repo)* de `tests/demo/test_demo_cases.py` son los de la sección 3, y son
   los únicos que quedan en todo el repo. Son deuda visible a propósito, y son **estrictos**: si
   alguien los quita sin resolver la decisión CI se pone roja, y el día que la decisión se resuelva
   CI también avisa, porque pasarán a `XPASS`. Eso es lo que se busca: que nadie se olvide de quitar
   la marca.
5. **El supuesto del ahorro del hogar** está anotado como límite en `estado.md`
   (*"la simulación supone que el hogar arranca sin ahorro y que guarda todo el excedente de los
   meses buenos"*). Es el supuesto del que depende todo lo de la sección 3, y contradice lo que
   advirtió el mentor: *"el cliente como vio mucha liquidez se fue de viaje"*. Vale decirlo en la
   presentación antes de que lo pregunten.
6. **Umbrales de negocio sin validar** *(04/12/2026)*. El semáforo del asesor (0.15 / 0.40 de
   P(atraso)), el piso de la meta en campaña (0.8), el riesgo que lo anula (0.7), el peso mínimo
   de los giros de campaña (25 %) y los cortes de cobranza (80 % del excedente, 20 % de no
   alcanzar) son supuestos del equipo. Quedaron en un solo lugar y configurables (`POLICY_*`):
   tabla, motivo de cada valor y pregunta para la Caja en
   [supuestos-a-validar.md](supuestos-a-validar.md).
7. **Convención de commits.** `fa3a81a feat(motor): Cambios Varios` no cumple
   [AGENTS.md](../AGENTS.md): la descripción va en minúsculas, en imperativo y dice qué cambió. Ese
   commit además mezcló un cambio de métrica, reescritura de tests y documentación, y por eso costó
   tanto rastrear qué se había roto.

---

## 6. Cómo verificar esta rama

```bash
git checkout fix/robustez-motor
cd backend && uv sync
uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest
```

Resultado esperado, medido el 03/12/2026 en Windows sobre esta rama ya rebasada: **ruff limpio,
pyright 0 errores, 1462 tests pasan, 66 se saltan** (los de Postgres, sin `--db-url`) **y 5 `xfail`,
0 fallos**. Los 5 son los de la sección 3, y son los únicos que quedan en el repo: los 6 del ETL
(`tests/etl/test_parsers_adversarial.py`) los resolvió Jeffry en `da9e46d`. Antes de esta rama, en
Windows fallaban 3.
