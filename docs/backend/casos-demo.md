# Casos de demo del motor

**Datos sintéticos** de `backend/tests/conftest.py`, no estimaciones para clientes reales. Regresión: `backend/tests/domain/test_demo_cases.py`. ENFEN `alert`, 1,000 trayectorias, semilla 2026, α=0.60 y β=0.30 de la fixture (no se sustituye α por el 0.40 propuesto por el experto). Plazo de 12 meses y TEA 35 %, salvo palta (30 %). Otros ingresos y otras cuotas: cero salvo donde se indican.

P(atraso): probabilidad de atrasarse en algún mes del plazo, redondeada a dos decimales. VP en soles enteros, descontado a la TEA. Recuperación: primer mes en que los cobros descontados alcanzan el 50 % del monto.

El plan B solo se ofrece si las cuotas si acepta reducen estrictamente la P(atraso) en `strong_nino` frente al estacional. Su aplicación requiere disparador y aceptación del cliente. Su P(atraso) normal usa el estacional vigente; en `strong_nino`, las cuotas si acepta. En estas tablas, VP y recuperación del plan B corresponden a las cuotas aceptadas; el objeto `Schedule` conserva las métricas del estacional vigente. Sin oferta, la tercera salida repite el estacional.

## 1. Zapatero en El Porvenir

**Qué cuenta:** cobrar más cuando vende permite recuperar antes; el plan B reduce el atraso bajo Niño fuerte y la alerta orienta al asesor.

Entrada: `footwear`, `el_porvenir`, S/ 15,000 desde 2027-01; ingreso S/ 6,000, gastos S/ 2,500; fuertes [1, 2, 3, 12], flojos [6, 8, 9], sin meses sin ingreso (`shoemaker_request`).

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.83 | 0.89 | 15,000 | 6 |
| Estacional | 0.47 | 0.87 | 15,000 | 3 |
| Plan B, si acepta | 0.47 | 0.78 | 15,000 | 6 |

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
| Estacional | 0.49 | 0.53 | 12,000 | 7 |
| Plan B (sin oferta; repite estacional) | 0.49 | 0.53 | 12,000 | 7 |

Se avisa que ε se relajó de 0.10 a 0.15. Mejorar el riesgo no implica recuperar antes en todos los negocios.

## 4. Turismo de playa en Florencia de Mora

**Qué cuenta:** anticipar el plazo de un crédito nuevo antes de la temporada de riesgo.

Entrada: `beach_tourism`, `florencia_de_mora`, S/ 8,000 desde 2026-07; ingreso S/ 5,500, gastos S/ 2,500; fuertes [1, 2, 12], flojos [6, 9], sin meses sin ingreso.

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.79 | 0.85 | 8,000 | 6 |
| Estacional | 0.56 | 0.68 | 8,000 | 6 |
| Plan B (sin oferta; repite estacional) | 0.56 | 0.68 | 8,000 | 6 |

Alerta baja: recomienda **6 meses**, antes de **enero de 2027**, cuando el riesgo sintético cruza el umbral 0.30 en esta zona. Se relaja ε a 0.30. El plan B se descarta porque las cuotas si acepta elevan la P(atraso) bajo Niño fuerte de 0.68 a 0.70. La tercera salida repite el estacional y se agrega el aviso: «El plan B no se ofrece: en esta zona no reduce el riesgo de atraso frente al cronograma estacional.» La historia es anticipar el plazo y ofrecer un plan B solo cuando reduce ese riesgo.
