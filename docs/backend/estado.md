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
| Caída del ingreso por escenario | BCRP en los años análogos 1998, 2017 y 2023 |
| Actividad principal de cada zona | Padrón SUNAT |

### API, agente e infraestructura
- **API REST** `/api/v1`: catálogos, estado ENFEN (lectura y cambio), cronogramas, perfil desde la conversación, explicación, sustento para el comité, oferta y reversión del plan B, cartera, planificación, exposición y reprogramación.
- **Agente LLM:** extrae el perfil, explica el resultado y redacta el sustento para el comité. Nunca decide la cuota y no recibe nombres, DNI ni RUC. Si falla, se usa una plantilla.
- **Supabase:** esquema, autenticación y rol de gerente regional.
- **Modo sin internet** (`OFFLINE_MODE`), Docker Compose y CI con ruff, pyright, pytest y la imagen Docker.

## Lo que no hay

### Datos de la Caja
- **Cartera sintética:** 600 créditos inventados, repartidos según el padrón SUNAT. La API lo avisa en `notices`.
- **Historial de pagos:** no hay, así que P(atraso) no se pudo comparar con atrasos reales.

### Datos que son supuestos o tienen límites
- **Temporada nacional:** es más suave que la de un negocio local (calzado varía entre 0.92 y 1.10). Por eso pesan más los meses fuertes y flojos que cuenta el cliente.
- **Turismo de playa:** no tiene serie propia. Se usan las pernoctaciones de toda La Libertad, que son casi planas.
- **Variabilidad del ingreso:** ±20 % de un mes a otro y ±10 % de un año a otro, valores sin calibrar.
- **Caída por escenario:** en 9 de 15 sectores no crece de lluvias a Niño extremo. Las series nacionales mezclan el Niño con otras crisis; en calzado, por ejemplo, la caída es 0 / 0 / 0.075.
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
