# Casos de demo del motor

**Datos sintéticos** de `backend/tests/conftest.py`, no estimaciones para clientes reales. Regresión: `backend/tests/domain/test_demo_cases.py`. ENFEN `alert`, 1,000 trayectorias, semilla 2026, α=0.40 y β=0.30 de la fixture. Plazo de 12 meses y TEA 35 %, salvo palta (30 %). Otros ingresos y otras cuotas: cero salvo donde se indican.

Los montos son múltiplos de S/ 500 y caben en la capacidad del 40 % del saldo neto, sin el aviso «supera la capacidad de pago».

P(atraso): probabilidad de atrasarse en algún mes del plazo, redondeada a dos decimales. VP en soles enteros, descontado a la TEA. Recuperación: primer mes en que los cobros descontados alcanzan el 50 % del monto.

El plan B solo se ofrece si las cuotas si acepta reducen estrictamente la P(atraso) en `strong_nino` frente al estacional. Su aplicación requiere disparador y aceptación del cliente. Su P(atraso) normal usa el estacional vigente; en `strong_nino`, las cuotas si acepta. En estas tablas, VP y recuperación del plan B corresponden a las cuotas aceptadas; el objeto `Schedule` conserva las métricas del estacional vigente. Sin oferta, la tercera salida repite el estacional.

## 1. Zapatero en El Porvenir

**Qué cuenta:** cobrar más cuando vende permite recuperar antes; el plan B reduce el atraso bajo Niño fuerte y la alerta orienta al asesor.

Entrada: `footwear`, `el_porvenir`, S/ 14,500 desde 2027-01; ingreso S/ 6,000, gastos S/ 2,500; fuertes [1, 2, 3, 12], flojos [6, 8, 9], sin meses sin ingreso (`shoemaker_request` con el monto sobrescrito en el caso).

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.81 | 0.88 | 14,500 | 6 |
| Estacional | 0.45 | 0.79 | 14,500 | 5 |
| Plan B, si acepta | 0.45 | 0.75 | 14,500 | 5 |

Se relaja ε de 0.10 a 0.15. La Caja recupera el 50 % un mes antes con el estacional.

Alerta media: las lluvias ya empezaron; recomienda un préstamo pequeño por 4 meses y crédito normal después.

## 2. Palta en La Esperanza y bodega del cónyuge

**Qué cuenta:** el hogar paga intereses durante el ciclo sin cosecha. Gracia **parcial** en agosto, septiembre y octubre de 2027, con cuotas de unos S/ 41 e `interest_only=True`.

Entrada: `agriculture`, `la_esperanza`, S/ 10,000 desde 2027-01, TEA 30 %; ingreso S/ 5,000, gastos S/ 1,500, otros ingresos del hogar S/ 2,000; fuertes [4, 5], sin ingreso [8, 9, 10], sin flojos. No se ajustaron ingresos: el balance del hogar de S/ 500 cubre los intereses iniciales de unos S/ 221.

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 1.00 | 1.00 | 10,000 | 6 |
| Estacional | 0.00 | 0.00 | 10,000 | 4 |
| Plan B (sin oferta; repite estacional) | 0.00 | 0.00 | 10,000 | 4 |

Sin alerta temprana. El 0.00 redondeado no garantiza el pago. Se compara contra cuota fija, no contra el crédito agrícola al vencimiento mencionado por el experto.

## 3. Comercio de campaña en el Cercado

**Qué cuenta:** la estacionalidad mejora el riesgo incluso sin plan B ni alerta climática.

Entrada: `seasonal_retail`, `trujillo_cercado`, S/ 12,000 desde 2027-01; ingreso S/ 6,500, gastos S/ 3,000; fuertes [7, 12], flojos [2, 6], sin meses sin ingreso.

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.58 | 0.62 | 12,000 | 6 |
| Estacional | 0.42 | 0.45 | 12,000 | 7 |
| Plan B (sin oferta; repite estacional) | 0.42 | 0.45 | 12,000 | 7 |

Se avisa que ε se relajó de 0.10 a 0.15. Mejorar el riesgo no implica recuperar antes en todos los negocios.

## 4. Turismo de playa en Florencia de Mora

**Qué cuenta:** anticipar el plazo de un crédito nuevo antes de la temporada de riesgo.

Entrada: `beach_tourism`, `florencia_de_mora`, S/ 4,000 desde 2026-07; ingreso S/ 5,500, gastos S/ 2,500; fuertes [1, 2, 12], flojos [6, 9], sin meses sin ingreso.

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.54 | 0.60 | 4,000 | 6 |
| Estacional | 0.44 | 0.53 | 4,000 | 6 |
| Plan B (sin oferta; repite estacional) | 0.44 | 0.53 | 4,000 | 6 |

Alerta baja: recomienda **6 meses**, antes de **enero de 2027**, cuando el riesgo sintético cruza el umbral 0.30 en esta zona. Se relaja ε a 0.30. El plan B se descarta porque las cuotas si acepta no reducen estrictamente la P(atraso) bajo Niño fuerte frente al estacional (0.53 redondeada). La tercera salida repite el estacional y se agrega el aviso: «El plan B no se ofrece: en esta zona no reduce el riesgo de atraso frente al cronograma estacional.» La historia es anticipar el plazo y ofrecer un plan B solo cuando reduce ese riesgo.

---

## Casos con los datos reales (API)

Los casos de arriba prueban el motor con la fixture sintética. Estos prueban **lo que se va a mostrar**: los mismos datos que sirve la API en el VPS (padrón SUNAT, BCRP, ICEN, ENFEN, CENEPRED y la lluvia de CHIRPS; en CI, la copia de `backend/data/fallback/`). Están en [`backend/data/demo/cases.json`](../../backend/data/demo/cases.json), con la entrada lista para `POST /schedules` y lo que hay que contar de cada uno. Regresión: `backend/tests/demo/test_demo_cases.py`, que los corre por la API.

Todos con ENFEN en `alert`, plazo de 12 meses y crédito que empieza en **diciembre de 2026**, el mes de la demo y de la evaluación. P(atraso) ponderada por escenario:

| Caso | Giro · zona | Exposición | P(atraso) fijo → estacional | Gracia | Plan B (P(atraso) strong_nino) | Alerta temprana |
| --- | --- | ---: | --- | --- | --- | --- |
| Agricultor | agricultura · Chocope | 0.94 | 1.00 → 0.04 | total, en la siembra | casi no cambia (0.036 → 0.031) | alta |
| Panadería | panadería · El Porvenir | 0.99 | 0.36 → 0.22 | — | ofrecido (0.301 → 0.265) | alta |
| Confecciones | confecciones · Florencia de Mora | 0.99 | 0.35 → 0.24 | — | ofrecido (0.278 → 0.250) | alta |
| Zapatero | calzado · El Porvenir | 0.99 | 0.59 → 0.37 | — | no se ofrece | alta |
| Bodega | bodega · Huaso (sierra) | 0.25 | 0.10 → 0.08 | — | no se ofrece | — |

En los cinco el VP del estacional es igual al del fijo.

El test exige en todos los casos que el estacional atrase menos que el fijo sin bajar el VP. Además revisa la gracia, la alerta y, donde se espera plan B, que baje el atraso en Niño fuerte **al menos 0.01**. Así un caso que quede al límite se detecta antes del ensayo.

- **Zapatero:** era el caso estrella, pero hoy no recibe plan B. Con las series nacionales, la caída del sector calzado sale 0 en lluvias fuertes y en Niño fuerte. Hay que decidirlo con Matías: un golpe local o que cada escenario caiga al menos como el anterior.
- **Bodega en la sierra:** sin alerta ni plan B aunque el ENFEN esté en alerta. Muestra que el Niño no baja las cuotas por adelantado y que la exposición no niega el crédito.
- **Los casos dependen de los datos.** Con la forma de la temporada de NASA POWER, la panadería recibía plan B empezando en enero de 2027; con la de CHIRPS, no. Al cambiar un ETL, este test dice qué historia de la demo cambió.
