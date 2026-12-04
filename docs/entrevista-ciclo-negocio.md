# Entrevista sobre el ciclo del negocio (Cajathon, diciembre 2026)

Resumen de la conversación con una persona de la Caja que conoce la evaluación de créditos y el comité, sobre **qué significa el problema de negocio NEG-01**, y de lo que cambia en el producto. Complementa la [entrevista con el mentor](entrevista-mentor.md) y la [entrevista con el experto financiero](entrevista-experto-financiero.md). La [propuesta](../Propuesta_NEG-01_UWUNTU.md) no se modifica.

> **Lo más importante:** lo que el asesor evalúa hoy (el disponible del cliente) es **un punto de su ciclo**, no su promedio. El cronograma tiene que ubicar al cliente en su ciclo (¿está subiendo, en la cima, bajando o en el valle?) y **moverse de forma correlativa** desde ahí: que pague más cuando el negocio está alto, poco o nada en el valle, y que devuelva el crédito lo más rápido posible **sin ahogarse**. Además, la herramienta tiene que darle al asesor **el sustento para el comité de créditos**.

---

## 1. Lo que dijo

### El problema: adaptar el crédito al ciclo del negocio del cliente
- Todo negocio tiene particularidades y lo afectan **factores internos y externos**: la zona donde funciona, la actividad principal de la zona y el rubro. Por eso tiene etapas de ventas altas y etapas de ventas bajas: ese es su **ciclo de negocio**.
- **Hoy:** el asesor evalúa que el cliente puede pagar S/ 700 y le da un crédito con cuota de S/ 700 todos los meses. Si lo evaluó cerca de la cima de su ciclo, a los dos meses sus ingresos pueden caer incluso por debajo de lo evaluado. El cliente hace todo lo posible por pagar: **"ruletea"**, pide prestado en otra entidad para pagar esta cuota, y se arma una bola de nieve. "No todos los meses el negocio es igualito", pero se cobra lo mismo cada mes.
- **Lo que se busca:** desde que se otorga el crédito, saber **en qué momento el cliente puede pagar más, en qué momento menos y en qué períodos**, y permitirle pagar **como realmente puede**.

### Cómo se arma el perfil y su ciclo
1. **Perfil del negocio**, con factores generales: **la zona, la actividad principal de la zona y el rubro**.
2. **Información libre** (INEI, Cámara de Comercio y otras fuentes) para evaluar la situación socioeconómica de los rubros y de la zona **en el tiempo**.
3. **Un modelo** que, con eso, proyecte el ciclo futuro de ese perfil: en qué meses tiene picos altos y bajos, y cada cuánto se repiten.

El perfil es **macro**: describe la forma del ciclo, no el tamaño de un cliente. "Este perfil está en un nivel de 100, pero el cliente llega a 10": el cliente se mueve **a su nivel**, correlativamente al ciclo. Forzarlo al nivel del perfil "lo mata de entrada".

### Del disponible a la cuota máxima
- El asesor evalúa al cliente (eso ya lo hace) y determina su **disponible para afrontar deuda**: la utilidad neta después de los gastos del negocio y de los gastos familiares.
- A ese disponible se le aplica un **factor menor que 1, que depende del producto**, para no comprometer toda la utilidad. Ejemplo: disponible S/ 1,000 y factor 0.7 → cuota máxima S/ 700.

### Ubicar al cliente en su ciclo
- Con el ciclo proyectado, hay que identificar **en qué momento del ciclo está el cliente el día de la evaluación** (por ejemplo, en diciembre): **creciente, cima, declive o valle**.
- Desde ese punto, la capacidad se mueve con el ciclo. Si está en creciente y hoy su disponible es S/ 1,000, "dentro de un período va a tener un disponible mayor": hoy paga S/ 700, en dos meses tal vez S/ 1,200 o S/ 2,000 al llegar a la cima. En el valle "es preferible que no me pagues", y cuando el negocio vuelve a crecer empieza a pagar de a pocos, y cada vez más.

### Cuotas de distinto monto y período
- Una cuota puede cubrir 20 días, otra 60 y otra 40. En cada una se calcula el **interés del período** y el resto va a **capital**. Ejemplo: a los 20 días paga S/ 700 (S/ 200 de interés y S/ 500 de capital); 40 días después, S/ 1,200.
- El modelo tiene que decir **en qué momento y cuánto es lo máximo que puede pagar**, y el crédito se acopla a eso. La intención es que el cliente **dé vuelta a su crédito lo más rápido posible, pero sin ahogarse**.

### Quién usa la herramienta
- **El asesor**, en la prospección, la evaluación y la propuesta de crédito: ingresa su evaluación y el modelo le dice cuánto puede pagar el cliente en cada período, con el monto y la tasa del crédito.
- **El comité de créditos:** el asesor presenta la propuesta al comité, que la aprueba. Como el cronograma ya no es una cuota igual cada mes, **la herramienta tiene que ayudar a sustentar por qué**: "este cliente tiene estas características; con estas características este perfil tiene este comportamiento; y este cliente se adapta a este movimiento".
- **No es una herramienta del cliente:** el cliente se hace evaluar por el asesor.

### Lo que pasó en la pandemia
- La SBS ordenó reprogramar de forma **masiva y unilateral**. Algunos clientes no lo habían pedido y querían seguir pagando: llamaban al asesor ("me he enterado de esto, ¿cuál es mi situación?") y **el asesor gestionaba la reversión** al cronograma anterior, por teléfono, porque había toque de queda.
- Coincide con el experto financiero: ningún cambio de cronograma se impone, y si se aplicó uno que el cliente no quiere, se revierte.

---

## 2. Lo que el producto ya cubre

| Lo que pidió | Cómo está hoy |
| --- | --- |
| Perfil por rubro y zona con fuentes libres | Temporada del giro con las series del BCRP por sector; exposición de la zona con CENEPRED y Overture; padrón SUNAT por zona y rubro; giro proveedor por contagio ([fuentes](backend/fuentes-datos-etl.md)) |
| El perfil da la forma; el cliente, el nivel | Los 12 factores del giro tienen promedio 1 y se multiplican por el ingreso del cliente; los meses fuertes y flojos que declara el cliente pesan más cuantos más declara (`domain/season.py`) |
| Pagar más en la cima y menos en el valle | Cronograma estacional (`domain/optimizer.py`): cuota máxima por mes según el excedente, cuota mínima para el hábito de pago y período de gracia en los meses sin ingreso |
| Disponible × factor del producto | `SURPLUS_ALPHA` sobre el excedente del hogar, que ya descuenta los gastos familiares y las cuotas de otros créditos |
| Devolver rápido sin ahogarse | Garantía `VP ≥ VP fijo`, tope de costo total para el cliente, P(atraso) por escenario y tiempo de recuperación para la Caja |
| Nada se cambia sin el cliente | Regla 5 y flujo del plan B: se ofrece, el cliente acepta y el asesor confirma |
| La herramienta es del asesor | El asesor ingresa la evaluación; el cliente no usa la aplicación |

---

## 3. Decisiones y cambios

| # | Decisión | Qué cambia | Dueño | Estado |
| --- | --- | --- | --- | --- |
| 1 | **El ingreso evaluado es el del mes de la evaluación, no el promedio.** Hoy `typical_monthly_income` se interpreta como el promedio de los meses con ingreso. Se ancla al mes de evaluación: ingreso del mes *m* = ingreso evaluado × f(*m*) / f(mes de evaluación). Si el asesor evalúa en la cima, los meses del valle quedan más bajos de lo que hoy supone el motor | **Cambio de contrato:** `evaluation_month` en `ClientProfile` (por defecto, el mes en que se pide el cronograma), el esquema de `/schedules` y `/profile`, y el prompt del agente. Mientras tanto, el formulario pide el **ingreso promedio** | Matías (`season.py`, `cash_flow.py`) y Jeffry (esquemas, agente) | Hecho (04/12/2026): `evaluation_month` opcional; sin él, el ingreso sigue siendo el promedio |
| 2 | **Mostrar en qué parte del ciclo está el cliente** (creciente, cima, declive, valle) y la curva de 12 meses de su perfil | Campo nuevo en la respuesta de `/schedules` con la fase y los factores de cada mes. El frontend lo dibuja junto al cronograma | Matías (factores) y Jeffry (esquema), frontend | Hecho en `POST /schedules` (`cycle`) |
| 3 | **La actividad principal de la zona entra en el perfil.** En una zona agrícola, hasta la bodega sigue la cosecha | Tabla `zone_main_activity` con la mezcla de rubros de cada zona (padrón SUNAT). La temporada del cliente combina la de su giro con la de la actividad principal de su zona | Jeffry (tabla) y Matías (peso en `monthly_factors`) | Hecho (04/12/2026): tabla usada en el sustento y peso en la temporada del cliente (`season.client_seasonality`), solo en zonas confiables de agro, agroexportación, pesca o pecuario |
| 4 | **Sustento para el comité de créditos.** Sube de prioridad frente a la explicación para el cliente (el mentor dijo que el cliente no necesita el detalle) | Explicación para el comité: características del cliente → comportamiento del perfil (fuentes) → fase del ciclo → cuota máxima por mes → comparación con la cuota fija (P(atraso), VP, recuperación). Sale de las cifras del motor; el LLM solo redacta | Jeffry (`agent/explanation.py`, endpoint), frontend | Hecho (`POST /schedules/committee-report`) |
| 5 | **Factor de capacidad por producto.** El ejemplo de esta entrevista es 0.7 del disponible; el experto financiero dijo 30–40 % del saldo neto. Pueden ser bases distintas (el disponible ya descuenta los gastos familiares) | `SURPLUS_ALPHA` en 0.40 (la regla del experto) hasta que la Caja confirme el valor y la base; más adelante, un factor por producto | Matías y Jeffry, con la Caja | Pregunta abierta |
| 6 | **"En el valle es preferible que no me pagues."** Hoy solo los meses sin ingreso tienen gracia; en los meses flojos con ingreso se cobra la cuota mínima (`CAPACITY_BETA`, hábito de pago) | Se mantiene la cuota mínima hasta que la Caja diga si en el valle se puede cobrar solo el interés o nada | Matías, con la Caja | Pregunta abierta |
| 7 | **Cuotas con períodos distintos** (20, 40 o 60 días) | El motor trabaja por meses. Para la demo, el cronograma mensual con montos distintos y meses de gracia cubre lo esencial. La extensión: fechas de pago libres, con interés del período = saldo × ((1 + TEA)^(días/360) − 1) | Matías (motor) y Jeffry (esquemas) | Fuera de la demo |
| 8 | **Revertir un cambio que el cliente no quiere**, como en la pandemia | Acción `revert` en el flujo del plan B (`confirmed → reverted`), con su historial; el asesor la registra a pedido del cliente | Jeffry (migración, `/evaluations/{id}/plan-b`), frontend | Hecho (migración 000006) |

Los números 1, 2, 4 y 8 cambian el contrato: se avisa a Matías y al frontend antes del commit (regla 10).

---

## 4. Preguntas abiertas para la Caja

1. ¿Cuál es el **factor por producto** y sobre qué se aplica: el disponible (después de los gastos familiares) o el saldo neto?
2. En los meses del **valle**, ¿se puede no cobrar nada o solo el interés, aunque el cliente tenga algo de ingreso?
3. ¿El sistema de la Caja admite **cuotas con períodos distintos** (20, 40, 60 días) o solo fechas mensuales?
4. ¿Qué espera ver el **comité** para aprobar un cronograma no uniforme: un formato o indicadores en particular?
