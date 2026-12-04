# Qué hay y qué no

Estado del backend al 04/12/2026. Sirve para responder al jurado sin inventar: qué está hecho y con datos reales, y qué falta o es sintético.

## Lo que sí hay

### Motor (`backend/app/domain/`)
- **Tres cronogramas por cliente:** fijo, estacional (programa lineal con HiGHS) y estacional con plan B.
- **Garantías con test:** VP ≥ VP fijo, cuota mínima fuera de la gracia, plan B solo con disparador ENFEN y en zonas de alto riesgo, costo total acotado.
- **Capacidad de pago:** cuota de hasta el 40 % del excedente esperado (regla del experto financiero). Si el crédito no cabe, el motor avisa con el monto máximo recomendable.
- **Período de gracia** total o parcial en los meses sin ingreso del ciclo productivo.
- **Simulación Monte Carlo** en 4 escenarios (normal, lluvias fuertes, Niño fuerte, Niño extremo), con P(atraso) por escenario y ponderada. P(atraso) cuenta el ahorro: un mes flojo no es atraso si el hogar lo cubre con lo que guardó en los meses buenos (métrica conservadora). Junto a ella, la **presión de pago** (`p_payment_pressure`) es la probabilidad de que alguna cuota supere el excedente de ese mes, sin ahorro previo: el riesgo de tener que "ruletear" (pedir prestado en otra entidad). La demo muestra las dos. El plan B se ofrece si baja la presión de pago en Niño fuerte, aunque suba P(atraso); el sustento del comité dice cuánto cambia cada una.
- **Plan B como oferta:** solo se ofrece si baja el atraso en un Niño fuerte, y solo se aplica si el cliente acepta.
- **Alerta temprana** para créditos nuevos, **backtest de cartera**, **planificación** por zona y mes, y **simulador de reprogramación y refinanciamiento**.
- **Ciclo del negocio:** el ingreso se ancla al mes de la evaluación cuando el perfil trae `evaluation_month` (si no, es el promedio), y la temporada del cliente suma la de la actividad principal de su zona, solo en zonas confiables de agro, agroexportación, pesca o pecuario (hoy Paiján, Pacanga y Pueblo Nuevo; peso máximo 0.5).
- **Contagio por proveedor:** el golpe del giro en cada escenario es el máximo entre el suyo y 0.5 × el de su proveedor (`SUPPLIER_CONTAGION`, supuesto sin fuente).
- **Validado** en los 27 giros × 84 zonas del catálogo con el contexto real (`docs/backend/validacion-motor.md`).
- **Entradas imposibles rechazadas:** el motor valida monto, TEA, importes del perfil y estacionalidad antes de calcular, así que no devuelve NaN ni revienta si lo llaman desde un notebook o un script (`tests/domain/test_robustness.py`).
- **4 casos de demo** con tests de regresión (`docs/backend/casos-demo.md`).

### Datos reales (fuentes públicas, copia en `backend/data/fallback/`)
| Dato | Fuente |
| --- | --- |
| Giros (27) y zonas (84 distritos) | Padrón SUNAT del 03/12/2026, límites HDX COD-AB y OSM |
| Temporada por giro | BCRP: series nacionales por sector; de La Libertad, solo turismo y agroexportación |
| Probabilidad base de cada escenario | ICEN del IGP, veranos de 1951 a 2026 |
| Ajuste por estado ENFEN | 108 comunicados ENFEN; el vigente es el N.° 21-2026 (alerta) |
| Exposición de cada zona | CENEPRED: susceptibilidad a inundación y huaico |
| Riesgo por zona y mes | Lluvia de CHIRPS v3.0 × exposición |
| Lluvia de la temporada en curso | CHIRPS v3.0 final y preliminar, hasta noviembre de 2026; señal informativa de "impacto confirmado por lluvia" |
| Caída del ingreso por escenario | BCRP en los años análogos 1998, 2017 y 2023 |
| Actividad principal de cada zona | Padrón SUNAT |

### API, agente e infraestructura
- **API REST** `/api/v1`: catálogos, estado ENFEN (lectura y cambio), cronogramas, perfil desde la conversación, explicación, sustento para el comité, oferta y reversión del plan B, cartera, planificación, exposición y reprogramación.
- **Agente LLM:** extrae el perfil, explica el resultado y redacta el sustento para el comité. Nunca decide la cuota y no recibe nombres, DNI ni RUC. Si falla, se usa una plantilla.
- **Supabase:** esquema, autenticación y rol de gerente regional.
- **Modo sin internet** (`OFFLINE_MODE`), Docker Compose y CI con ruff, pyright, pytest y la imagen Docker.

### Rendimiento (medido el 04/12/2026)

Medición en el VPS (8 núcleos), datos de `data/fallback/`, `AUTH_REQUIRED=false`, sin LLM (plantilla), 1000 trayectorias, mediana de 7 llamadas por caso, con los 5 casos de `data/demo/cases.json` en su plazo y a 36 meses. Los tiempos incluyen validar, el motor y serializar la respuesta (TestClient). Arranque de la API: ~0.4 s.

**Dónde se va el tiempo.** El motor entero cuesta 20-45 ms; no es lo que "demora". Lo que demora es la llamada al LLM del sustento para el comité (`POST /schedules/committee-report`), que no se puede medir aquí sin `LLM_API_KEY` y puede tardar segundos (tope de 15 s, luego plantilla). Antes, cada vez que el frontend pedía el sustento (otro cronograma elegido, un reintento, el doble montaje de React en desarrollo) se recalculaba el motor y se volvía a llamar al LLM.

Pasos de `generate_schedules` (ms, mediana; plazo de 36 meses; los pasos anidados no suman):

| Caso | Simulación | LP (nº) | `optimize_seasonal` | `plan_b` | `_build` ×3 | `p_late` ×4 | Presión de pago ×4 | Alerta temprana | Ingreso esperado | Temporada y factores | Total motor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| agricultor_chocope | 6.1 | 10.0 (2) | 5.0 | 5.4 | 6.8 | 4.3 | 1.7 | 0.2 | 0.3 | 0.2 | 24.7 |
| panaderia_el_porvenir | 5.7 | 8.3 (2) | 4.1 | 4.9 | 6.1 | 4.0 | 1.6 | 0.1 | 0.3 | 0.2 | 22.6 |
| confecciones_florencia_de_mora | 3.0 | 9.2 (2) | 5.0 | 4.8 | 6.8 | 4.3 | 1.7 | 0.2 | 0.3 | 0.1 | 20.5 |
| zapatero_el_porvenir | 2.9 | 14.0 (8) | 7.1 | 7.8 | 5.9 | 3.7 | 1.7 | 0.1 | 0.2 | 0.1 | 24.6 |
| bodega_huaso | 5.7 | 4.4 (1) | 4.5 | 0.1 | 5.2 | 3.5 | 1.2 | 0.1 | 0.3 | 0.2 | 18.6 |

El peor caso es `zapatero_el_porvenir` a 12 meses: 108 ms de motor, 101 ms en 42 LP de HiGHS (la relajación de ε y dos búsquedas binarias de 14 pasos del monto máximo recomendable, una en el estacional y otra en el plan B; unos 2,5 ms cada LP). Fuera de ese caso, ninguna otra optimización del motor (vectorizar, juntar `p_late` con la presión de pago, no repetir el ingreso esperado) ahorra más de 1-2 ms, y se descartó para no tocar el motor.

Tiempo por endpoint (ms, mediana), antes y después de la caché:

| Caso (plazo) | `POST /schedules` antes | después | sustento, 1.ª vez, antes | después | sustento repetido, antes | después |
| --- | --- | --- | --- | --- | --- | --- |
| agricultor_chocope (12) | 28.7 | 32.9 | 25.7 | 19.4 | 28.8 | 17.3 |
| agricultor_chocope (36) | 42.5 | 43.1 | 45.4 | 22.2 | 45.0 | 15.4 |
| panaderia_el_porvenir (12) | 28.6 | 33.6 | 28.1 | 20.8 | 26.2 | 19.8 |
| panaderia_el_porvenir (36) | 34.0 | 43.7 | 33.2 | 19.3 | 36.9 | 15.3 |
| confecciones_florencia_de_mora (12) | 25.4 | 30.9 | 24.2 | 14.3 | 25.1 | 11.7 |
| confecciones_florencia_de_mora (36) | 34.6 | 44.4 | 37.7 | 15.7 | 34.8 | 15.2 |
| zapatero_el_porvenir (12) | 123.0 | 123.5 | 136.7 | 18.3 | 120.8 | 19.7 |
| zapatero_el_porvenir (36) | 36.1 | 49.1 | 36.9 | 18.9 | 37.4 | 15.0 |
| bodega_huaso (12) | 22.3 | 26.0 | 21.9 | 15.0 | 22.2 | 14.7 |
| bodega_huaso (36) | 29.8 | 35.7 | 29.7 | 16.3 | 30.4 | 12.7 |

`POST /schedules` no cambia (el motor es el mismo; la diferencia es ruido de la medición, cada llamada con la caché vacía). El sustento ya no recalcula el motor cuando se pidió antes `POST /schedules` con la misma solicitud, y repetirlo no vuelve a llamar al LLM: lo que queda (12-20 ms) es el costo de validar y serializar. Los números (cuotas, P(atraso), presión de pago, VP, `cycle`, `capacity`) son **idénticos** bit a bit: se comparó la respuesta completa de los 10 casos antes y después.

**Cachés** (`backend/app/api/cache.py`, en memoria, **por proceso**: cada worker de uvicorn tiene la suya):
- *Motor*: llave = solicitud normalizada + estado ENFEN y su versión + parámetros; 128 entradas (LRU). La comparten `POST /schedules` y el sustento. Entrega copias, así nadie altera lo guardado.
- *Sustento del comité*: llave = lo anterior + cronograma elegido + fecha de hoy en Lima + señal de lluvia + actividad principal de la zona; 128 entradas (LRU). Solo se guarda el texto del LLM o el de la plantilla cuando no hay LLM: la plantilla por una falla del LLM **no** se guarda, para que el siguiente intento vuelva a probar.
- Dos peticiones idénticas a la vez calculan una sola vez (la otra espera): el doble montaje de React en desarrollo ya no llama dos veces al LLM.
- `PUT /enfen/status` sube la versión del ENFEN (`EnfenStore.current_with_version`) y vacía ambas cachés. Un resultado de otro estado nunca se reutiliza, aunque otro worker cambie el ENFEN. Con varios workers, el cambio solo llega a los demás por Supabase al reiniciar: es una limitación que ya existía.
- Las cachés suponen que el contexto de datos y los catálogos no cambian tras el arranque (se cargan una vez en `main.lifespan`).

Pruebas: `tests/api/test_result_cache.py` (LRU, tope, un solo cálculo a la vez, errores sin guardar, invalidación con el ENFEN, plantilla por falla del LLM, tiempo de 36 meses < 2 s) y `tests/domain/test_optimizer.py::test_time_with_36_months` (< 5 s).

**Si el sustento sigue lento:** el costo es del LLM (`LLM_MODEL`, ahora `claude-sonnet-5-5` con `effort: low` y tope de 15 s). Un modelo más rápido para el sustento es una decisión de configuración, no de código.

### Rendimiento de la cartera (`POST /portfolio/simulation`, medido el 04/12/2026)

Mismo VPS y datos que arriba, 600 clientes sintéticos, 200 trayectorias por cliente. Antes: ~8 s en **cada** llamada (7.4-8.6 s, cualquier escenario o estado ENFEN). Dónde se iba (por llamada, 600 clientes): 6.4 s en 2782 LP de HiGHS (de ellos, 1.9 s en `max_affordable_amount` de 70 clientes sobre capacidad), 3.9 s en `plan_b`, 2.8 s en `optimize_seasonal`, 0.8 s en `_build`, 0.36 s en la simulación Monte Carlo, 0.07 s en el ingreso esperado y 0.05 s en la alerta (los pasos anidan, no suman).

Hallazgo: el motor por cliente **no depende del escenario de la cartera ni del estado ENFEN** (el ENFEN solo pondera los escenarios en `p_late_weighted`, que la cartera no usa). Los cuatro escenarios repetían el mismo cálculo.

Cambios (`backend/app/domain/portfolio.py`, `backend/app/api/portfolio_service.py`): `simulate_portfolio` se parte en `evaluate_clients` (motor por cliente, resultado liviano) y `aggregate_portfolio` (suma por escenario, igual que antes). El servicio guarda lo evaluado en un LRU (`ResultCache`, 8 entradas) con llave = cartera + parámetros, y cada escenario o filtro de zonas solo agrega. Como el ENFEN no influye, **cambiarlo no invalida ni recalcula** (`tests/api/test_portfolio_cache.py` lo vigila con los tres estados; si el motor algún día lo usara dentro de un escenario, hay que añadirlo a la llave). Opcional, apagado por defecto (activado en `compose.yaml`): `PORTFOLIO_WORKERS=N` evalúa por trozos en procesos `spawn` (misma semilla por cliente, resultados en el orden de la cartera, idénticos) y `PORTFOLIO_PRECOMPUTE=true` precalcula en segundo plano tras el arranque, sin bloquear `/health`. Si los procesos fallan, se calcula en uno solo.

| Llamada | Antes | Después (1 proceso) | Después (4 procesos) |
| --- | --- | --- | --- |
| 1.ª, en frío | 8.2 s | 7.4 s (igual) | ver nota |
| otro escenario, otras zonas o otro estado ENFEN | 7.4-8.6 s | 15-20 ms | 15-20 ms |

Nota: con 4 procesos el primer cálculo en frío incluye arrancar los procesos (~4 s con el VPS cargado) y el siguiente cálculo en caliente baja a ~2.4 s; con `PORTFOLIO_PRECOMPUTE` ese costo ocurre tras el arranque y la primera consulta ya sale en ~20 ms. Los 8 resultados (4 escenarios × 2 estados ENFEN) más el filtro de zona son idénticos al antes, comparados campo por campo.

## Lo que no hay

### Datos de la Caja
- **Cartera sintética:** 600 créditos inventados, repartidos según el padrón SUNAT. La API lo avisa en `notices`.
- **Historial de pagos:** no hay, así que P(atraso) no se pudo comparar con atrasos reales.

### Datos que son supuestos o tienen límites
- **Temporada nacional:** es más suave que la de un negocio local (calzado varía entre 0.92 y 1.10). Por eso pesan más los meses fuertes y flojos que cuenta el cliente.
- **Turismo de playa:** no tiene serie propia. Se usan las pernoctaciones de toda La Libertad, que son casi planas.
- **Variabilidad del ingreso:** ±20 % de un mes a otro y ±10 % de un año a otro, valores sin calibrar.
- **Caída por escenario:** las series nacionales mezclan el Niño con otras crisis, y en 9 de 15 sectores la caída calibrada no crecía de lluvias a Niño extremo. Se fuerza el orden con el máximo acumulado (`normal ≤ lluvias ≤ fuerte ≤ extremo`) al armar la tabla y otra vez al cargarla; en esos sectores el escenario alto repite la caída del más suave (imprenta: 0.185 / 0.185 / 0.185). Calzado y pesca ya cumplían el orden: 0 / 0 / 0.075 y 0 / 0 / 0.665. Es un supuesto de diseño, no una medición ([fuentes-datos-etl.md §2.6](fuentes-datos-etl.md)).
- **Impacto confirmado por lluvia:** señal informativa (no cambia el motor ni la oferta del plan B). Se mide desde enero y se confirma al cierre de febrero, marzo o abril (2.0 veces lo normal en la costa árida, 1.75 en el resto), así que **hoy, con solo noviembre, ninguna zona puede estar confirmada**. En la costa árida CHIRPS subestima los cocientes (señal relativa); el preliminar puede cambiar al salir el final; hay que correr el ETL cada mes ([fuentes-datos-etl.md §2.5](fuentes-datos-etl.md)).
- **Ajuste ENFEN:** depende solo del estado (inactivo, vigilancia o alerta), no de la tabla de probabilidades del comunicado vigente. El estado de vigilancia es el promedio de los otros dos.
- **Ahorro del hogar:** la simulación supone que el hogar arranca sin ahorro y que guarda todo el excedente de los meses buenos.

### Parámetros por confirmar con la Caja
| Parámetro | Valor | De dónde sale |
| --- | --- | --- |
| Cuota máxima (`SURPLUS_ALPHA`) | 40 % del excedente | Experto financiero; falta confirmar si va por producto |
| Probabilidad máxima de no poder pagar en un mes (`LATE_EPSILON`) | 10 % | Supuesto |
| Cuota mínima en meses con ingreso (`CAPACITY_BETA`) | 30 % del excedente | Supuesto |
| Cuota mínima fuera de la gracia | 25 % de la cuota fija | Supuesto |
| Riesgo desde el que se activan el plan B y la alerta (`ZONE_ALERT_THRESHOLD`) | 0.30 | Supuesto |
| Costo extra máximo frente al fijo (`TOTAL_COST_CAP`) | 5 % | Supuesto |

### Funciones que no están
- **Frontend:** tiene pantallas de evaluación y reprogramación; le faltan las 3 vistas de gerencia (planificación, cartera y exposición, [revision-y-pendientes.md §4.3](../revision-y-pendientes.md)).
- **Despliegue en el VPS:** pendiente (Jeffry).
