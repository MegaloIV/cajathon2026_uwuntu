# Entrevista con el experto financiero (Cajathon, diciembre 2026)

Resumen de la conversación con un experto en crédito a microempresarios, hecha con el [guion](guion_experto_financiero.md), y de lo que cambia en el producto. Complementa la [entrevista con el mentor](entrevista-mentor.md). Las decisiones ya están aplicadas en el [README](../README.md), en [STACK.md](../STACK.md), en [AGENTS.md](../AGENTS.md) y en el [reparto del backend](backend/README.md). La [propuesta](../Propuesta_NEG-01_UWUNTU.md) no se modifica.

> **El cambio más importante:** ninguna reprogramación se impone. En la pandemia hubo reprogramaciones masivas hechas por las entidades sin que el cliente las pidiera, y llegaron quejas de clientes que sí podían pagar y no querían tener la deuda más tiempo. **El plan B ya no se activa solo:** el disparador lo habilita, el asesor le envía la simulación al cliente y se aplica solo si el cliente la acepta.

---

## 1. Lo que dijo el experto

### Cómo se evalúa hoy un crédito: tres variables
1. **Récord histórico:** consulta en las centrales de riesgo (Sentinel, Equifax). Dice si el cliente paga puntual, con retraso, o si nunca tuvo crédito.
2. **Cuantitativa:** cuánto vende (el **cuaderno** de ventas, el registro del POS si tiene, fotos), la visita al negocio (inventario; en un restaurante, cuántas mesas y hornillas, para contrastar lo que declara) y **todo lo que sale**: gastos del negocio, gastos del hogar (comida, hijos, pensiones, luz, agua, internet, talleres) y **las cuotas de otros créditos**. Con eso arma el flujo de caja: ingresos, egresos y **saldo neto**.
3. **Cualitativa:** lo que los números todavía no muestran y **baja** la cuota que permite la parte cuantitativa. Ejemplos: un embarazo en el hogar (gastos de control los próximos meses) o que **van a abrir la pista** frente al negocio.

**Regla de capacidad:** la cuota no debe pasar del **30 % al 40 % del saldo neto**. Ejemplo: ingresos S/ 5,000, egresos S/ 3,000 y cuotas de otros créditos S/ 300 → saldo neto S/ 1,700 → cuota de entre S/ 500 y S/ 650. Si además hay un embarazo, bajarla a unos S/ 300–350.

### Reprogramación
- **Siempre a solicitud del cliente**, nunca porque a la Caja se le ocurra: el cliente puede tener otros negocios u otros ingresos y querer seguir pagando igual.
- Se toma el **saldo de capital** de las cuotas que faltan y se arma un cronograma nuevo con la **cuota que el cliente ahora puede pagar** (por ejemplo, de S/ 1,000 a S/ 500), **extendiendo el plazo** para que calce.
- **Requiere una nueva evaluación** con las tres variables:
  - Se vuelve a consultar la central de riesgo. Si desde el desembolso el cliente sacó créditos en otras entidades (BCP, Mibanco, Interbank…), hay **sobreendeudamiento** y no se reprograma: "solo patea el problema para el final", y el área de riesgos no lo aprobaría.
  - La cuota nueva sale de la capacidad de pago actual (por ejemplo, S/ 100–150 si las ventas cayeron).
- Si el cliente **no puede pagar nada** durante un tiempo (por ejemplo, seis meses sin ventas), **no aplica reprogramación**.

### Refinanciamiento
- Se toma **toda la deuda** y se vuelve a poner como un **crédito nuevo**.
- Ahí sí se puede dar un **período de gracia** solicitado por el cliente, de **hasta unos 3 meses**.

### Propuesta del experto: un simulador para el asesor
- Que el asesor pueda generar un cronograma nuevo a partir de **lo que el cliente dice que puede pagar**: "si te reprogramo, pagas esto en este tiempo; si te refinancio, pagas esto".
- **Flujo:** el asesor hace la evaluación → envía la simulación al cliente → **si el cliente acepta**, el asesor confirma y le envía el contrato nuevo.
- Así el cliente siente que la Caja lo acompaña en los momentos difíciles, y se cuida su reporte en las centrales de riesgo.
- Lo planteó para **comercio y servicios**.

### Agricultura: ya existe el crédito agrícola
- Es un producto aparte: **no usa el método francés**. Se paga **al vencimiento**, con la venta de la cosecha (por ejemplo, la papa: se siembra en diciembre y se cosecha a los 7–8 meses).
- Los asesores ya evalúan a los agricultores con ese producto.

### Qué hace "mejor" a un cronograma
- **Para el cliente:** la cuota más baja.
- **Para la Caja:** recuperar el dinero en el menor tiempo.
- **El mejor es un punto intermedio**, distinto para cada cliente: una reprogramación es una negociación, y las dos partes tienen que sentir que ganan. No puede ser tan largo que la Caja no recupere ni tan corto que el cliente no pueda pagar.

### El cliente y los canales
- La reprogramación la pedía el cliente. En la pandemia las entidades reprogramaron de oficio y hubo quejas: reprogramar significa tener la deuda más tiempo.
- Le parece bien que el cliente reciba la simulación (por ejemplo, en una aplicación) y la acepte, pero siempre con la evaluación del asesor detrás.

---

## 2. Decisiones para el producto

| # | Decisión | Qué cambia | Dónde |
| --- | --- | --- | --- |
| 1 | **El plan B se ofrece, no se impone.** El disparador (ENFEN en alerta o emergencia en la zona) lo **habilita** para los clientes de zonas de alto riesgo; el asesor envía la simulación; **se aplica solo si el cliente la acepta** y el asesor la confirma | Reemplaza "se activa solo, sin que el cliente pida nada" (guion, 3.4). El motor no cambia: el cronograma con plan B ya existe; cambia quién decide activarlo | README 1 y 6.5, AGENTS, `plan_b.py`, frontend |
| 2 | **Antes de confirmar un plan B o una reprogramación, el asesor revisa el sobreendeudamiento** (nuevos créditos en otras entidades). La herramienta lo **recuerda**; no consulta centrales de riesgo | Paso en la confirmación (checklist del asesor) | Frontend, `evaluations` |
| 3 | **Tope de cuota: 30–40 % del saldo neto.** `SURPLUS_ALPHA` pasa de 0.60 a **0.40** | Cambia el valor por defecto. Antes de cambiarlo, Matías valida que el optimizador siga encontrando solución con `CAPACITY_BETA=0.30` (la ventana entre β y α queda angosta) | `.env.equipo`, `config.py`, README 6.4 |
| 4 | **El excedente descuenta las cuotas de otros créditos.** Campo nuevo en el perfil: `other_debt_payments` (soles al mes). Excedente = ingreso del negocio × (1 − caída) + otros ingresos del hogar − gastos fijos − cuotas de otros créditos | **Cambio de contrato** (`contract.py`, esquemas, agente LLM): se avisa a Matías y al frontend | Perfil, simulación, agente |
| 5 | **Simulador de reprogramación y refinanciamiento** para créditos que ya existen: con el saldo de capital, la TEA y la cuota que el cliente puede pagar, calcula el plazo nuevo (reprogramación) o un crédito nuevo con gracia de hasta 3 meses (refinanciamiento), y compara cuota, plazo, costo total y VP | Funcionalidad nueva, **prioridad a decidir** (abajo). Encaja con el plan B: es la herramienta para cuando el golpe ya llegó | `POST /restructuring/simulation` (propuesto) |
| 6 | **Indicadores para los dos lados:** para el cliente, la cuota máxima y el costo total; para la Caja, el VP y el **tiempo de recuperación** (plazo efectivo). El cronograma recomendado es un punto intermedio: ya lo garantizan `VP ≥ VP fijo` y el tope de costo total | Agregar el tiempo de recuperación a las métricas y mostrar las dos miradas | `metrics.py`, esquemas, frontend |
| 7 | **La herramienta cubre la parte cuantitativa y una parte de la cualitativa; no reemplaza la evaluación.** El récord histórico (centrales de riesgo) queda fuera: lo sigue haciendo el asesor con sus herramientas | Se dice así en la demo | README 1 y "Fuera de alcance" |
| 8 | **Agricultura:** la Caja ya tiene el crédito agrícola, que se paga al vencimiento. Nuestro cronograma estacional con gracia total se le parece. En los casos agrícolas de la demo comparamos contra ese producto, no solo contra la cuota fija | Casos de demo; decidir si se agrega un tipo `harvest_bullet` | Pregunta abierta |

### Lo que se confirma de la entrevista con el mentor
- **La capacidad se mide por el hogar** y con un flujo de caja completo (ingresos, gastos del negocio y del hogar).
- **Las obras o los gastos que se vienen bajan la cuota:** es la misma idea que "factores internos en el cronograma", ahora con ejemplos (embarazo, apertura de pista).
- **Refinanciar es el último recurso** y daña la cartera: por eso el indicador de refinanciaciones evitadas.

## 3. Lo que hay que construir o cambiar

| Tarea | Quién | Bloque |
| --- | --- | --- |
| Redactar el plan B como oferta: `plan_b` trae los meses activables y la cuota durante el plan B; **no hay activación automática** en el motor. Tests: sin disparador no se ofrece; en zona de bajo riesgo no hay plan B | Matías | 2 |
| `other_debt_payments` en `ClientProfile` (`contract.py`) y en la simulación del excedente; test del ejemplo del experto (S/ 5,000 − 3,000 − 300 = S/ 1,700) | Matías (contrato con Jeffry) | 1 |
| Validar el optimizador con `SURPLUS_ALPHA=0.40` en todos los giros y zonas; después cambiar el valor en `.env.equipo` y en `config.py` | Matías → Jeffry | 1 |
| `other_debt_payments` en los esquemas de `/profile` y `/schedules`, y en el prompt del agente ("¿tiene créditos en otras entidades? ¿cuánto paga al mes?"). Avisar al frontend | Jeffry | 1 |
| Tiempo de recuperación del capital en las métricas y en la respuesta | Matías + Jeffry | 2 |
| Flujo de aceptación del plan B: estados `offered`, `accepted`, `rejected`, `confirmed`; recordatorio de revisar sobreendeudamiento antes de confirmar. Tabla en Supabase cuando se decida el alcance | Jeffry + frontend | 2 |
| Simulador de reprogramación y refinanciamiento (`domain/restructuring.py` + `POST /restructuring/simulation`), si se aprueba | Matías + Jeffry | 3 (o 2) |
| Eventos esperados en el perfil (gastos que vienen o meses de caída por obras): `expected_events` | Por decidir | 3 |

## 4. Preguntas que quedan abiertas

- **¿Entra el simulador de reprogramación y refinanciamiento?** Recomendación: en el bloque 3, salvo que el equipo lo vea como lo más vistoso de la demo. Con el motor actual es poco código (cuota objetivo → plazo nuevo), y responde a lo que el experto pidió.
- **¿El plan B aceptado cuenta como reprogramación ante la SBS?** El experto no habló de la regulación. Supuesto: se presenta como una **reprogramación preaprobada y voluntaria**, y la redacción legal queda fuera de alcance.
- **Tasa de descuento para el VP** (pregunta 1 del guion) y **pérdida esperada** (pregunta 2): no se respondieron. Seguimos descontando a la TEA del crédito.
- **Tope de costo total para el cliente** (pregunta 9): sin respuesta. Supuesto: `TOTAL_COST_CAP=0.05`.
- **Agricultura:** ¿agregamos un cronograma tipo crédito agrícola (pago al vencimiento) o lo dejamos como referencia en la demo?
- **¿Qué tan seguido cambia la cuota que el cliente dice que puede pagar?** Para el simulador: ¿se usa la que declara o la que sale de la nueva evaluación? El experto dijo que la segunda manda.
