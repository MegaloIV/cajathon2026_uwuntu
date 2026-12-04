# Tareas de Matías: motor de cálculo

Dueño de: `backend/app/domain/` (salvo `contract.py`, compartido) y `backend/tests/domain/`. Reparto general y contrato con la API: [README.md](README.md).

**Tu objetivo:** que `generate_schedules` devuelva los 3 cronogramas correctos, rápidos (menos de 5 s) y **siempre** dentro de las reglas de la Caja, **para cualquier empresa**: cualquier giro y zona del catálogo SUNAT, no un caso fijo.

**Reglas del motor** (de la propuesta y el README):
- `domain/` **no importa FastAPI, Pydantic ni la base de datos**: solo NumPy, SciPy y `contract.py`. Todo se prueba con pytest y se puede usar desde un notebook.
- La simulación usa **semilla fija** (`np.random.default_rng(p.seed)`): mismos números en cada corrida de la demo.
- El LLM **no** decide la cuota: el motor recibe un `ClientProfile` ya armado.
- **Factores internos en el cronograma, externos en el plan B** ([entrevista con el mentor](../entrevista-mentor.md)): el cronograma estacional se optimiza en el escenario normal; el Niño nunca baja las cuotas por adelantado.
- **El plan B se ofrece, no se activa solo** ([entrevista con el experto](../entrevista-experto-financiero.md)): el motor arma el cronograma con plan B y dice cuándo está disponible; aplicarlo lo decide el cliente.

---

## Bloque 0 · Esqueleto

- [x] **`domain/contract.py`, junto con Jeffry** (contrato, sección 2 del README). *La API ya está construida sobre él.*
- [x] **`backend/tests/conftest.py`**: fixture con un **`DataContext` sintético** con giros de **temporadas distintas** (por ejemplo, uno agrícola, uno manufacturero, uno de comercio de campaña y uno de turismo de playa) y zonas de **exposición alta y baja**, más `Parameters` por defecto. Así los tests cubren perfiles variados desde el inicio. Es tu base para trabajar sin esperar los datos reales.
- [x] **`domain/metrics.py`**:
  - cuota fija (método francés) desde monto, TEA y plazo;
  - VP para la Caja de cualquier cronograma (descontando a la TEA);
  - costo total para el cliente.
  - *Terminado cuando:* hay tests con un caso calculado a mano (por ejemplo, S/ 15 000, TEA 35 %, 12 meses).

## Bloque 1 · Funcionalidad crítica

- [x] **`domain/scenarios.py` → `scenario_probabilities(status, ctx)`**: `base_probabilities` × `enfen_adjustment[status]`, normalizado para que sume 1.
  - *Tests:* suma 1, y pasar de `inactive` a `alert` sube las probabilidades de Niño.
- [x] **`domain/season.py` + `domain/cash_flow.py`**: ingreso esperado mes a mes = ingreso típico × estacionalidad del giro, ajustado con los meses fuertes y flojos del perfil (promedio ponderado entre el giro y el cliente). Los `no_income_months` tienen ingreso del negocio cero. **Ingreso del hogar** = negocio + `other_household_income`. Golpe por escenario = `shock[scenario][business_type]`, escalado por `zone_exposure`.
- [x] **`domain/simulation.py`**: Monte Carlo vectorizado → arreglo `(escenario, trayectoria, mes)` de **excedente = ingreso − gastos fijos**. Unas 1000 trayectorias, sin bucles de Python por trayectoria.
  - *Tests:* misma semilla, mismo resultado; la media converge al flujo esperado.
- [x] **`domain/optimizer.py`** (cronograma **estacional**, en el **escenario normal**): `scipy.optimize.linprog(method="highs")` con las restricciones de [STACK.md §6.2](../../STACK.md):
  - `VP ≥ VP fijo`;
  - `c_t ≤ cuantil_ε(excedente_t)`;
  - `c_t ≤ α·E[excedente_t]`;
  - `c_t ≥ β·E[excedente_t]` en meses con ingreso (no dejar liquidez ociosa);
  - `c_t ≥ c_min`;
  - `Σc ≤ (1+tope)·Σ fija`.

  El objetivo es **maximizar la holgura mínima**. Si no hay solución, relajar ε por pasos y devolver el aviso.
  - *Tests obligatorios:* **siempre `VP ≥ VP fijo` y `c_t ≥ c_min`**, y un caso sin solución que se relaja.
- [x] **P(atraso) por escenario**: con las trayectorias, el porcentaje con caja acumulada negativa al pagar alguna cuota. También la versión ponderada por las probabilidades de los escenarios.
- [x] **Presión de pago por escenario** (`metrics.payment_pressure`): el porcentaje de trayectorias en que alguna cuota supera el excedente de ese mes, sin ahorro previo. También ponderada. Se muestra junto a P(atraso).
- [x] **`generate_schedules(req, status, ctx, p)`**: arma el `ScheduleResult` con **fijo** y **estacional** (el de plan B puede ir igual al estacional, y `early_warning` en `None`, hasta el bloque 2).
  - *Terminado cuando:* corre en **menos de 5 s** con 1000 trayectorias y 36 meses, medido en un test.

**✅ Integración 1 (con Jeffry):** `POST /schedules` real de punta a punta. Cambiar el ENFEN cambia probabilidades y cronogramas.

## Bloque 2 · Demo completa

- [x] **`domain/grace.py`**: período de gracia en los `no_income_months` del ciclo productivo.
  - **Parcial** (solo intereses) si `other_household_income − gastos` cubre los intereses; si no, **total**.
  - El capital se recupera desde la cosecha, manteniendo `VP ≥ VP fijo`.
  - *Tests:* sin meses sin ingreso no hay gracia; con gracia se cumple el VP; la parcial paga exactamente los intereses.
- [x] **`domain/plan_b.py`**: cronograma **estacional + plan B**, de reserva.
  - Solo se arma si la zona supera `zone_alert_threshold` en algún mes del plazo; si no, `plan_b` va en `None` y el cronograma es igual al estacional.
  - Meses activables: la temporada de lluvias (`zone_monthly_risk`).
  - Disparador: alerta del ENFEN **o** emergencia en la zona.
  - Durante los meses activos, cuota = `c_min`; la diferencia se recupera en los **meses fuertes del giro**, manteniendo `VP ≥ VP fijo`.
  - Nunca aumenta el monto prestado.
  - *Tests:* sin disparador no se ofrece; con disparador cumple VP y `c_min`; en zona de bajo riesgo no hay plan B.
  - **No se activa solo:** `plan_b` describe la oferta (meses activables, cuota mínima, recuperación). Que el cliente la acepte se registra fuera del motor.
- [x] **`domain/early_warning.py`**: alerta temprana. Si el plazo se cruza con meses de `zone_monthly_risk ≥ zone_alert_threshold`, devolver el nivel, los meses de riesgo y el **plazo máximo para terminar antes de la temporada**, con la recomendación (capital de trabajo corto, préstamo pequeño durante las lluvias, normal después). **Nunca niega el crédito.**
- [x] **`domain/portfolio.py`** 🔁: backtest de la cartera sintética con fijo / estacional / estacional + plan B → % en atraso en el escenario Niño, **refinanciaciones evitadas** y VP para la Caja de cada uno. Debe correr la cartera completa en un tiempo razonable para la demo (vectorizar por cliente si hace falta).
- [x] **`domain/planning.py`** 🔁 → `plan_zones(...)`: por zona × mes, riesgo, cartera expuesta, `lending_target_factor` (menor en meses de riesgo de zonas expuestas) y `collection_weight`. Es la vista que más valoró el mentor, para los gerentes regionales.
- [x] **Validar el motor en todos los giros × zonas** del catálogo SUNAT, con los datos reales de Jeffry (test parametrizado):
  - **siempre** (si falla, es un error): `VP ≥ VP fijo`, `c_t ≥ c_min`, 3 cronogramas, menos de 5 s;
  - **se espera** (si no se cumple, se revisa y se explica): el estacional baja la P(atraso) en el escenario normal frente al fijo, y el plan B la baja en el escenario Niño.
  - Salida: un reporte de qué combinaciones no mejoran y por qué (por ejemplo, giros sin temporada marcada).
- [x] **Casos de demo**: elegir 3 o 4 negocios de **giros y zonas distintos** (uno agrícola con período de gracia, comercio de campaña, una zona muy expuesta con alerta temprana y otra poco expuesta) que muestren bien la diferencia entre cronogramas. Dejarlos como tests de regresión con los números esperados.
- [x] **Revisar los supuestos** (`LATE_EPSILON`, `SURPLUS_ALPHA`, `CAPACITY_BETA`, `ZONE_ALERT_THRESHOLD`, `TOTAL_COST_CAP`) y anotar cuáles se pueden explicar en la demo y cuáles faltan definir con la Caja. *(Tabla "Parámetros por confirmar con la Caja" en [estado.md](estado.md).)*
- [x] **Del experto financiero** ([entrevista](../entrevista-experto-financiero.md)):
  - **`other_debt_payments`** en `ClientProfile` (`contract.py`, con Jeffry) y restarlo en el excedente de `cash_flow.py` y `simulation.py`. *Test:* el ejemplo del experto (ingresos S/ 5,000, egresos S/ 3,000, cuotas de otros créditos S/ 300 → saldo neto S/ 1,700).
  - **Validar `SURPLUS_ALPHA=0.40`** (30–40 % del saldo neto) en todos los giros × zonas con `CAPACITY_BETA=0.30`: cuántos casos relajan ε o caen al fijo. Si son muchos, proponer bajar β. Avisar a Jeffry para cambiar el `.env.equipo`.
  - **Tiempo de recuperación** en `metrics.py` (por ejemplo, el mes en que se recupera el 50 % y el 100 % del capital en valor presente): es el indicador de la Caja que pidió el experto.

- [x] **De la entrevista sobre el ciclo del negocio** ([resumen](../entrevista-ciclo-negocio.md), sección 3). Hechas las decisiones 1 y 3 (04/12/2026); quedan solo las preguntas abiertas para la Caja.
  - **Anclar el ingreso al mes de la evaluación** (decisión 1): hoy `monthly_factors` interpreta `typical_monthly_income` como el promedio de los meses con ingreso. Propuesta: `evaluation_month` en `ClientProfile` e ingreso del mes *m* = ingreso evaluado × f(*m*) / f(mes de evaluación). *(Hecho: `evaluation_month` es opcional y `season.income_scale` hace la escala; sin él, el ingreso sigue siendo el promedio. El motor rechaza un mes sin ingreso. Tests en `tests/domain/test_zone_contagion_anchor.py`.)* *Test:* el mismo cliente evaluado en su mes fuerte y en su mes flojo da cuotas distintas en el valle.
  - **Fase del ciclo** (decisión 2): *hecha en la API* (`app/agent/cycle.py`, con tu `monthly_factors`, sin tocar `domain/`). Revisar si el criterio (cima = cuarto superior del rango del cliente) te parece bien.
  - **Actividad principal de la zona** (decisión 3): cuánto pesa la temporada de la actividad principal de la zona frente a la del giro en `monthly_factors`. *La tabla ya está* (`app/datasets/zone_activity.py`, con `seasonality` de 12 factores por zona y `reliable`). Propuesta de peso y sus límites en [fuentes-datos-etl.md §2.11](fuentes-datos-etl.md#211-actividad-principal-de-la-zona-zone_main_activity): con el padrón actual, la construcción domina 23 de las 34 zonas confiables, así que conviene un peso bajo o aplicarlo solo cuando la actividad principal es agro o pesca. *(Hecho con esa variante: `season.zone_season_weight` y `season.client_seasonality`, con `ZoneSeason` y `DataContext.zone_season` en `contract.py`. Solo pesa en zonas confiables con sector `agriculture`, `agroexport`, `fishing` o `livestock`; w = 0.5 · min(1, HHI/0.25) · min(1, amplitud/0.5), así que hoy aplica en Paiján, Pacanga y Pueblo Nuevo.)*
  - **Valle y factor por producto** (decisiones 5 y 6): preguntas abiertas para la Caja; no cambiar `SURPLUS_ALPHA` ni `CAPACITY_BETA` hasta tener respuesta.

**✅ Integración 2 (con Jeffry y el equipo de React):** ensayo completo de los 4 puntos de la demo.

## Bloque 3 · Si sobra tiempo

- [x] Modelo jerárquico bayesiano (PyMC) por giro × zona, **ajustado fuera de línea** con un script. Los parámetros se guardan en `data/processed/` y `cash_flow.py` solo los lee. Nunca se muestrea durante una petición. *(Hecho el 04/12/2026 con el alcance que permiten los datos: nivel jerárquico por **sector del BCRP**, no por zona, porque no hay ingreso por zona; la zona sigue entrando por `season.client_seasonality`. `scripts/bayes_seasonality.py` guarda `sector_seasonality_bayes` y `sector_income_volatility`; `datasets/context.py` usa la primera como temporada principal y la segunda llena `DataContext.income_volatility`, que `simulation.py` lee. Modelo, priors, diagnósticos y resultados en [fuentes-datos-etl.md §2.12](fuentes-datos-etl.md#212-modelo-bayesiano-de-la-temporada-y-la-volatilidad-sector_seasonality_bayes-sector_income_volatility).)*
- [x] Calibrar el golpe de cada escenario con años análogos (1998, 2017, 2023) en las series del BCRP y la lluvia de PISCO. *(`scripts/shock_analogs.py`; la tabla está en [estado.md](estado.md). En 9 de 15 sectores la caída cruda no crecía de lluvias a Niño extremo; se fuerza el orden con el máximo acumulado.)*
- [x] Contagio por rubro proveedor en el escenario de cada cliente. *(Opción 1 de [fuentes-datos-etl.md §2.7](fuentes-datos-etl.md): `drop_by_scenario` usa max(golpe propio, `SUPPLIER_CONTAGION` × golpe del proveedor), con `SUPPLIER_CONTAGION = 0.5`, supuesto sin fuente. No cambia el contrato.)*

---

- [x] **`domain/restructuring.py`** (si el equipo lo aprueba): simulador para créditos que ya existen.
  - `reschedule`: saldo de capital, TEA y cuota que el cliente puede pagar → plazo nuevo (método francés). Error claro si la cuota no cubre los intereses.
  - `refinance`: toda la deuda como crédito nuevo, con gracia total o parcial de hasta 3 meses.
  - Devuelve cuota, plazo, costo total, VP y tiempo de recuperación de cada opción.

## Lo que necesitas de Jeffry
| Qué | Cuándo | Mientras tanto |
| --- | --- | --- |
| `contract.py` acordado | Bloque 0 | — (se hace juntos) |
| Clave de dotenvx para tu `.env` ([entorno.md](../entorno.md)) | Bloque 0 | El motor no la necesita: corre con la fixture |
| `DataContext` real (estacionalidad, `base_probabilities`, `enfen_adjustment`, exposición) | Bloque 1 | Fixture sintética de `conftest.py` |
| `zone_monthly_risk` real (CENEPRED + temporada de lluvias) | Bloque 2 | Fixture: zonas de riesgo alto de noviembre a abril |
| Cartera sintética cargada | Bloque 2 | Cartera generada en el test |

## Lo que Jeffry necesita de ti
| Qué | Cuándo |
| --- | --- |
| `generate_schedules` y `scenario_probabilities` funcionando con la fixture | Bloque 1 |
| Backtest de cartera y `plan_zones` | Bloque 2 |

## Hallazgos de los tests adversariales (03/12/2026)

La API y los cargadores ya frenan estas entradas, pero el motor no se protege solo. Caso mínimo de cada uno. **Los seis de validación quedaron resueltos el 03/12/2026 con guardas en `domain/` y tests en `tests/domain/test_robustness.py`; el primero se resolvió el 04/12/2026 con una decisión, no con un arreglo.**

- [x] **Urgente para la demo: la historia del estacional.** *(Resuelto el 04/12/2026 por decisión del equipo.)* Con P(atraso) por caja acumulada (`fa3a81a`), el fijo atrasa menos que el estacional en 4 de los 5 casos reales. Se mantiene `p_late` tal cual, porque es la métrica conservadora, y se agrega la **presión de pago** (`payment_pressure`, `p_payment_pressure`): la probabilidad de que en alguna cuota del plazo la cuota supere el excedente **de ese mes**, sin ahorro previo; es el riesgo de tener que "ruletear" (pedir prestado en otra entidad para pagar la cuota de un mes flojo, según la [entrevista del ciclo del negocio](../entrevista-ciclo-negocio.md)). El mentor advirtió que el cliente no guarda. La demo muestra los dos indicadores y, con la presión de pago, el estacional tiene menos presión que el fijo en los 5 casos reales ([casos de demo](casos-demo.md)). El plan B se ofrece ahora si baja la presión de pago en Niño fuerte (estrictamente menor que la del estacional); ya no se exige que `p_late` no suba, pero la subida queda a la vista y el sustento para el comité la dice. Con los casos reales se ofrece en la panadería (presión 0.289 → 0.239, `p_late` 0.006 → 0.022) y en las confecciones (0.272 → 0.236, 0.009 → 0.027); `test_some_real_case_gets_a_meaningful_plan_b` ya no es `xfail`.

  Medido el 03/12/2026 (JuanDiego), antes de la decisión: acotar la caja acumulada en el optimizador y un factor de retención ρ en `p_late` no cambian la historia (con ahorro perfecto el fijo gana por construcción; con ρ ≥ 0.3 todo empata). P(atraso) normal va de 0.005 a 0.04: ahí no hay riesgo que reducir, y por eso la ventaja del estacional se muestra en la presión de pago.
- [x] `scenario_probabilities` con `base_probabilities["normal"] = nan` devuelve las 4 probabilidades en NaN (`total <= 0` es falso con NaN); con `heavy_rains = -0.5` devuelve probabilidades negativas. *(Resuelto: `scenarios.py` rechaza probabilidades base no finitas o negativas antes de normalizar.)*
- [x] `season.monthly_factors(ClientProfile([], [], [], 1000, 500), np.array([nan] + [1.0] * 11))` devuelve 12 NaN; con `[-5.0] + [2.0] * 11`, un factor de -2.5. *(Resuelto: `season.py` exige 12 factores finitos, no negativos y de promedio positivo.)*
- [x] `generate_schedules` con `typical_monthly_income=inf` lanza el `ValueError` interno de SciPy (`linprog`), y con `nan` devuelve cronogramas finitos sin aviso. *(Resuelto: `_validate` exige monto, TEA e importes del perfil finitos.)*
- [x] Perfiles imposibles pasan sin error: los 12 meses sin ingreso, un mes fuerte que además es sin ingreso, `fixed_expenses` negativo. *(Resuelto: `_validate` rechaza importes negativos, los 12 meses sin ingreso y un mes declarado fuerte y sin ingreso a la vez.)*
- [x] `months_in_term(date(9999, 12, 1), 3)` da `['9999-12', '10000-01', '10000-02']`. *(Resuelto: `months_in_term` rechaza un plazo que pase del año 9999 o no positivo.)*
- [x] `simulate_restructuring(outstanding_principal=10000, total_debt=12000, annual_rate=0.35, affordable_installment=1e7, refinance_term_months=24, start_month=date(2027, 1, 1), grace_months=0, grace_kind="full")`: la opción `reschedule` trae `regular_installment=10000000.0`, pero su única cuota es de 10 253.24. *(Resuelto: `_build` informa una cuota que el cliente realmente paga.)*
