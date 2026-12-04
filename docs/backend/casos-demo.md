# Casos de demo del motor

**Datos sintéticos** de `backend/tests/conftest.py`, no estimaciones para clientes reales. Regresión: `backend/tests/domain/test_demo_cases.py`. ENFEN `alert`, 1,000 trayectorias, semilla 2026, α=0.40 y β=0.30 de la fixture. Plazo de 12 meses y TEA 35 %, salvo palta (30 %). Otros ingresos y otras cuotas: cero salvo donde se indican.

Los montos son múltiplos de S/ 500 y caben en la capacidad del 40 % del saldo neto, sin el aviso «supera la capacidad de pago».

P(atraso): proporción de trayectorias con caja acumulada Σ(excedente − cuota) < −1e-9 en algún mes con cuota positiva, sin ahorro inicial; el ahorro de los meses buenos paga los flojos y el déficit en gracia se arrastra. Se redondea a tres decimales. VP en soles enteros, descontado a la TEA. Recuperación: primer mes en que los cobros descontados alcanzan el 50 % del monto.

El plan B solo se ofrece si las cuotas si acepta reducen estrictamente la presión de pago en `strong_nino` frente al estacional (regla del 04/12/2026; la P(atraso) puede subir y se muestra al lado). Las tablas sintéticas de abajo se volvieron a medir el 04/12/2026 con el motor actual y siguen iguales (`uv run pytest -s tests/domain/test_demo_cases.py` las verifica con dos decimales). Su aplicación requiere disparador y aceptación del cliente. Su P(atraso) normal usa el estacional vigente; en `strong_nino`, las cuotas si acepta. En estas tablas, VP y recuperación del plan B corresponden a las cuotas aceptadas; el objeto `Schedule` conserva las métricas del estacional vigente. Sin oferta, la tercera salida repite el estacional.

## 1. Zapatero en El Porvenir

**Qué cuenta:** cobrar más cuando vende permite recuperar antes; el plan B reduce el atraso bajo Niño fuerte y la alerta orienta al asesor.

Entrada: `footwear`, `el_porvenir`, S/ 14,500 desde 2027-01; ingreso S/ 6,000, gastos S/ 2,500; fuertes [1, 2, 3, 12], flojos [6, 8, 9], sin meses sin ingreso (`shoemaker_request` con el monto sobrescrito en el caso).

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.003 | 0.175 | 14,500 | 6 |
| Estacional | 0.014 | 0.381 | 14,500 | 5 |
| Plan B, si acepta | 0.014 | 0.299 | 14,500 | 5 |

Se relaja ε de 0.10 a 0.15. La Caja recupera el 50 % un mes antes con el estacional. Con ahorro acumulado, el fijo tiene menor P(atraso) normal (0.003 frente a 0.014): cobrar más al inicio con el estacional deja menos reserva para meses posteriores. No se promete menor atraso estacional en este caso.

Alerta media: las lluvias ya empezaron; recomienda un préstamo pequeño por 4 meses y crédito normal después.

## 2. Palta en La Esperanza y bodega del cónyuge

**Qué cuenta:** el hogar paga intereses durante el ciclo sin cosecha. Gracia **parcial** en agosto, septiembre y octubre de 2027, con cuotas de unos S/ 41 e `interest_only=True`.

Entrada: `agriculture`, `la_esperanza`, S/ 10,000 desde 2027-01, TEA 30 %; ingreso S/ 5,000, gastos S/ 1,500, otros ingresos del hogar S/ 2,000; fuertes [4, 5], sin ingreso [8, 9, 10], sin flojos. No se ajustaron ingresos: el balance del hogar de S/ 500 cubre los intereses iniciales de unos S/ 221.

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.000 | 0.000 | 10,000 | 6 |
| Estacional | 0.000 | 0.000 | 10,000 | 4 |
| Plan B (sin oferta; repite estacional) | 0.000 | 0.000 | 10,000 | 4 |

Sin alerta temprana. El fijo pasa de 1.000 a 0.000: el ahorro de la cosecha cubre también sus cuotas en meses sin cosecha. No hay mejora estricta del estacional en esta muestra. El 0.000 observado no garantiza el pago. Se compara contra cuota fija, no contra el crédito agrícola al vencimiento mencionado por el experto.

## 3. Comercio de campaña en el Cercado

**Qué cuenta:** la estacionalidad mejora el riesgo incluso sin plan B ni alerta climática.

Entrada: `seasonal_retail`, `trujillo_cercado`, S/ 12,000 desde 2027-01; ingreso S/ 6,500, gastos S/ 3,000; fuertes [7, 12], flojos [2, 6], sin meses sin ingreso.

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.082 | 0.116 | 12,000 | 6 |
| Estacional | 0.075 | 0.092 | 12,000 | 7 |
| Plan B (sin oferta; repite estacional) | 0.075 | 0.092 | 12,000 | 7 |

Se avisa que ε se relajó de 0.10 a 0.15. Mejorar el riesgo no implica recuperar antes en todos los negocios.

## 4. Turismo de playa en Florencia de Mora

**Qué cuenta:** anticipar el plazo de un crédito nuevo antes de la temporada de riesgo.

Entrada: `beach_tourism`, `florencia_de_mora`, S/ 4,000 desde 2026-07; ingreso S/ 5,500, gastos S/ 2,500; fuertes [1, 2, 12], flojos [6, 9], sin meses sin ingreso.

| Cronograma | P(atraso) normal | P(atraso) strong_nino | VP (S/) | Recuperación 50 % (mes) |
| --- | ---: | ---: | ---: | ---: |
| Fijo | 0.008 | 0.008 | 4,000 | 6 |
| Estacional | 0.023 | 0.023 | 4,000 | 6 |
| Plan B (sin oferta; repite estacional) | 0.023 | 0.023 | 4,000 | 6 |

Alerta baja: recomienda **6 meses**, antes de **enero de 2027**, cuando el riesgo sintético cruza el umbral 0.30 en esta zona. Se relaja ε a 0.30. El plan B se descarta porque las cuotas si acepta no bajan la presión de pago bajo Niño fuerte frente al estacional. La tercera salida repite el estacional y se agrega el aviso: «El plan B no se ofrece: en esta zona no reduce la presión de pago en un Niño fuerte frente al cronograma estacional.» La historia es anticipar el plazo y ofrecer un plan B solo cuando reduce ese riesgo. El estacional queda por encima del fijo en P(atraso), 0.023 frente a 0.008, tanto en normal como en Niño fuerte; las cuotas iniciales mayores dejan menos ahorro.

---

## Casos con los datos reales (API)

Los casos de arriba prueban el motor con la fixture sintética. Estos prueban **lo que se va a mostrar**: los mismos datos que sirve la API en el VPS (padrón SUNAT, BCRP, ICEN, ENFEN, CENEPRED y la lluvia de CHIRPS; en CI, la copia de `backend/data/fallback/`). Están en [`backend/data/demo/cases.json`](../../backend/data/demo/cases.json), con la entrada lista para `POST /schedules` y lo que hay que contar de cada uno. Regresión: `backend/tests/demo/test_demo_cases.py`, que los corre por la API.

Todos con ENFEN en `alert`, plazo de 12 meses y crédito que empieza en **diciembre de 2026**, el mes de la demo y de la evaluación. **Cifras recalculadas el 04/12/2026** con el motor actual, por la API (`POST /api/v1/schedules` con `TestClient`), sin Supabase ni LLM ni sesión (`DATABASE_URL` y `LLM_API_KEY` vacíos, `AUTH_REQUIRED=false`, `OFFLINE_MODE` por defecto), parámetros por defecto (α=0.40, β=0.30, ε=0.10), 1,000 trayectorias y semilla 2026. Con `data/processed/` y con solo la copia de `data/fallback/` (la de CI) salen idénticas. Para regenerarlas, desde `backend/`:

```bash
uv run python - <<'EOF'
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

settings = Settings(_env_file=None, database_url=None, llm_api_key=None, auth_required=False)
cases = json.loads(Path("data/demo/cases.json").read_text("utf-8"))
with TestClient(create_app(settings)) as client:
    for case in cases:
        client.put("/api/v1/enfen/status", json={"status": case["enfen_status"]})
        result = client.post("/api/v1/schedules", json=case["request"]).json()
        warning = result["early_warning"]
        print(case["id"], "· alerta:", warning and warning["level"], "· avisos:", result["notices"])
        for s in result["schedules"]:
            late, pressure = s["p_late"], s["p_payment_pressure"]
            print(
                f"  {s['kind']:<16} P(atraso) {late['normal']:.3f} {late['strong_nino']:.3f} "
                f"{s['p_late_weighted']:.4f} · presión {pressure['normal']:.3f} "
                f"{pressure['strong_nino']:.3f} {s['p_payment_pressure_weighted']:.3f} · "
                f"VP {s['lender_pv']:,.0f} · recupera mes {s['recovery_time_months']} · "
                f"gracia {s['grace_period'] and s['grace_period']['kind']} · "
                f"plan B {s['plan_b'] is not None}"
            )
EOF
```

P(atraso) ponderada por escenario:

| Caso | Giro · zona | Exposición | P(atraso) fijo → estacional | Gracia | Plan B (P(atraso) strong_nino) | Alerta temprana |
| --- | --- | ---: | --- | --- | --- | --- |
| Agricultor | agricultura · Chocope | 0.94 | 1.0000 → 0.0039 | total, en la siembra (enero a marzo de 2027) | no se ofrece | alta |
| Panadería | panadería · El Porvenir | 0.99 | 0.0000 → 0.0000 | — | ofrecido (0.000 → 0.000) | alta |
| Confecciones | confecciones · Florencia de Mora | 0.99 | 0.0000 → 0.0000 | — | ofrecido (0.000 → 0.003) | alta |
| Zapatero | calzado · El Porvenir | 0.99 | 0.0745 → 0.1516 | — | no se ofrece | alta |
| Bodega | bodega · Huaso (sierra) | 0.25 | 0.0000 → 0.0000 | — | no se ofrece | — |

En los cinco el VP del estacional es igual al del fijo en soles enteros (el estacional queda unos céntimos arriba). La Caja recupera la mitad en el mismo mes 6 que con el fijo, salvo el agricultor (mes 7, por la gracia) y el zapatero (mes 4). Con los umbrales por defecto (POLICY_AMBER_P_LATE 0.15, POLICY_RED_P_LATE 0.40), el estacional del zapatero sale en **ámbar** (0.152) y el fijo del agricultor en **rojo**; el resto en verde. El zapatero (S/ 15,000) recibe además el aviso «supera la capacidad de pago»: el monto máximo recomendable con 12 meses es S/ 14,499.

**Sexto caso (04/12/2026): zapatero con una obra frente al taller** (`zapatero_obra_el_porvenir`). El mismo zapatero con un evento esperado (`expected_events`): van a abrir la pista en mayo y junio de 2027 y venderá 40 % menos. El evento baja el ingreso antes de simular: el estacional cobra la cuota mínima esos dos meses y lo recupera en la campaña escolar, y la P(atraso) ponderada sube frente al caso sin obra (medido el 04/12/2026: fijo 0.075 → 0.095, estacional 0.152 → 0.283; la presión de pago ponderada, fijo 0.800 → 0.971 y estacional 0.755 → 0.895). Con la obra, el monto máximo recomendable baja a S/ 7,710 y sale el aviso «supera la capacidad de pago». El sustento dice "evento: -40 % de ingresos de mayo a junio de 2027"; la descripción de la obra no va al LLM. Trae `credit_bureau` normal y sin deudas vencidas, así que la alerta sigue siendo solo la climática (alta).

### P(atraso) y presión de pago (decisión del 04/12/2026)

La **presión de pago** es la probabilidad de que alguna cuota supere el excedente **de ese mes**, sin ahorro previo (el riesgo de "ruletear"). P(atraso) cuenta la caja acumulada y supone que el hogar ahorra; con ella el fijo atrasa menos que el estacional solo en el zapatero (0.075 frente a 0.152); en la panadería, las confecciones y la bodega empatan en 0.000, y en el agricultor gana el estacional. La demo muestra los dos. Medido el 04/12/2026 con 1,000 trayectorias, semilla 2026 y el comando de arriba. Plan B, con la regla «se ofrece si baja la presión de pago en Niño fuerte»: se ofrece en la panadería (presión 0.028 → 0.009, P(atraso) 0.000 → 0.000) y en las confecciones (0.072 → 0.043, P(atraso) 0.000 → 0.003); **en las confecciones la P(atraso) sube un poco**: el comité la ve junto a la presión, y el sustento lo dice. No se ofrece en el agricultor ni en el zapatero (no baja la presión) ni en la bodega (el motor no lo genera).

| Caso | Cronograma | P(atraso) normal | P(atraso) strong_nino | P(atraso) ponderada | Presión normal | Presión strong_nino | Presión ponderada |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Agricultor | Fijo | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| | Estacional | 0.002 | 0.004 | 0.004 | 0.000 | 0.000 | 0.000 |
| | Plan B (no ofrecido) | 0.002 | 0.004 | 0.004 | 0.000 | 0.000 | 0.000 |
| Panadería | Fijo | 0.000 | 0.000 | 0.000 | 0.016 | 0.167 | 0.110 |
| | Estacional | 0.000 | 0.000 | 0.000 | 0.002 | 0.028 | 0.017 |
| | Plan B (ofrecido) | 0.000 | 0.000 | 0.000 | 0.002 | 0.009 | 0.006 |
| Confecciones | Fijo | 0.000 | 0.000 | 0.000 | 0.081 | 0.192 | 0.153 |
| | Estacional | 0.000 | 0.000 | 0.000 | 0.018 | 0.072 | 0.051 |
| | Plan B (ofrecido) | 0.000 | 0.003 | 0.002 | 0.018 | 0.043 | 0.036 |
| Zapatero | Fijo | 0.072 | 0.072 | 0.075 | 0.796 | 0.796 | 0.800 |
| | Estacional | 0.146 | 0.146 | 0.152 | 0.747 | 0.747 | 0.755 |
| | Plan B (no ofrecido) | 0.146 | 0.146 | 0.152 | 0.747 | 0.747 | 0.755 |
| Bodega | Fijo | 0.000 | 0.000 | 0.000 | 0.001 | 0.001 | 0.001 |
| | Estacional | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| | Plan B (sin plan B) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

**Ojo:** la tabla se midió el 04/12/2026 con el motor y los datos de ese día; si cambia la simulación (p. ej. la volatilidad) o un ETL, hay que volver a medir con el comando de arriba.

El test de API `tests/demo/test_demo_cases.py` exige en todos los casos lo que sigue siendo cierto (VP del estacional ≥ fijo, gracia y alerta esperadas) y, con la decisión del equipo, que el estacional tenga **menos presión de pago ponderada que el fijo**: se cumple en los 6 casos de `cases.json`. `test_accumulated_cash_p_late_can_favor_the_fixed_schedule` deja documentado, sin `xfail`, que con P(atraso) por caja acumulada el fijo puede ganar (hoy, en el zapatero, con y sin obra). `test_some_real_case_gets_a_meaningful_plan_b` ya no lleva `xfail`: la panadería (0.019) y las confecciones (0.029) bajan la presión de pago en Niño fuerte más de 0.01 con el plan B.

- **Zapatero:** era el caso estrella, pero hoy no recibe plan B (no baja la presión de pago). Con las series nacionales, la caída del sector calzado sale 0 en lluvias fuertes y en Niño fuerte. Hay que decidirlo con Matías: un golpe local o que cada escenario caiga al menos como el anterior.
- **Bodega en la sierra:** sin alerta ni plan B aunque el ENFEN esté en alerta. Muestra que el Niño no baja las cuotas por adelantado y que la exposición no niega el crédito.
- **Los casos dependen de los datos.** Con la forma de la temporada de NASA POWER, la panadería recibía plan B empezando en enero de 2027; con la de CHIRPS, no. Al cambiar un ETL, este test dice qué historia de la demo cambió.

## Comparación antes y después de contar el ahorro

Mismas entradas, datos y parámetros en ambas mediciones; solo cambia la definición de P(atraso). Cada terna sigue **fijo / estacional / plan B** (sin oferta, el tercero repite el estacional). Son probabilidades, no porcentajes. Los cuatro primeros casos usan la fixture sintética; los cinco restantes, los JSON de respaldo y los parámetros indicados arriba. Las cifras previas de esta tabla se recalcularon: algunas de la documentación anterior usaban otros parámetros. **Es un registro histórico** del cambio de definición: las cifras «después» de los casos con datos reales son las de ese momento; las vigentes (04/12/2026) están en las tablas de arriba.

| Caso | Normal: antes → después | strong_nino: antes → después |
| --- | --- | --- |
| Zapatero sintético | 0.811 / 0.450 / 0.450 → 0.003 / 0.014 / 0.014 | 0.880 / 0.788 / 0.752 → 0.175 / 0.381 / 0.299 |
| Palta sintética | 1.000 / 0.000 / 0.000 → 0.000 / 0.000 / 0.000 | 1.000 / 0.000 / 0.000 → 0.000 / 0.000 / 0.000 |
| Comercio sintético | 0.585 / 0.417 / 0.417 → 0.082 / 0.075 / 0.075 | 0.622 / 0.447 / 0.447 → 0.116 / 0.092 / 0.092 |
| Turismo sintético | 0.535 / 0.444 / 0.444 → 0.008 / 0.023 / 0.023 | 0.599 / 0.526 / 0.526 → 0.008 / 0.023 / 0.023 |
| Agricultor Chocope | 1.000 / 0.013 / 0.013 → 1.000 / 0.079 / 0.079 | 1.000 / 0.013 / 0.013 → 1.000 / 0.103 / 0.096 |
| Panadería El Porvenir | 0.252 / 0.138 / 0.138 → 0.000 / 0.004 / 0.004 | 0.454 / 0.289 / 0.239 → 0.001 / 0.006 / 0.006 |
| Confecciones Florencia de Mora | 0.284 / 0.168 / 0.168 → 0.002 / 0.005 / 0.005 | 0.399 / 0.272 / 0.236 → 0.007 / 0.009 / 0.009 |
| Zapatero El Porvenir | 0.587 / 0.464 / 0.464 → 0.007 / 0.030 / 0.030 | 0.587 / 0.464 / 0.464 → 0.007 / 0.030 / 0.030 |
| Bodega Huaso | 0.099 / 0.076 / 0.076 → 0.000 / 0.004 / 0.004 | 0.099 / 0.076 / 0.076 → 0.000 / 0.004 / 0.004 |

Otras regresiones de dominio actualizadas por la misma regla:

- Zapatero de S/ 15,000 (`test_optimizer.py`, escenario normal): fijo 0.827 → 0.004; estacional 0.526 → 0.030. La afirmación de mejora estacional se sustituye por estos valores: cobrar más al inicio reduce el ahorro disponible.
- Palta con S/ 1,200 de otros ingresos y gracia total (`test_grace.py`, escenario normal): fijo 1.000 → 0.000; estacional 0.000 → 0.000. El ahorro previo cubre ambos cronogramas; ya no hay una mejora estricta por la gracia en esta muestra.
