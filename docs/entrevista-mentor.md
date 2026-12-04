# Entrevista con el mentor (Cajathon, diciembre 2026)

Resumen de la retroalimentación del mentor, que conoce la operación de la Caja, y de lo que cambia en el producto. Las decisiones ya están aplicadas en el [README](../README.md), en [STACK.md](../STACK.md) y en el [reparto del backend](backend/README.md). La [propuesta](../Propuesta_NEG-01_UWUNTU.md) no se modifica: es el documento entregado.

---

## 1. Lo que dijo el mentor

### Factores internos y factores externos
- **Internos** (la temporada del negocio, el ciclo de cultivo, los ingresos del hogar): se conocen con **alta probabilidad**. Se pueden planificar en el cronograma.
- **Externos** (Fenómeno El Niño, lluvias): solo se pueden **estimar, no predecir con exactitud**. Además no afectan a todo el país por igual: dependen de la zona.

### Período de gracia para el ciclo productivo
Ejemplo de la palta: entre la siembra y la cosecha pasan unos 6 meses sin ingresos del cultivo.
- **Gracia total:** no paga nada esos meses; empieza a pagar con la cosecha.
- **Gracia parcial:** paga **solo intereses**, y el capital cuando vende la cosecha. Se usa cuando el hogar tiene otros ingresos, por ejemplo la bodega de la esposa.
- En microfinanzas la capacidad de pago se mide por **el hogar (la sociedad conyugal)**, no solo por el titular.

### El Niño no va en el cronograma base: va como plan B de reserva
- **No conviene dar de entrada un cronograma con cuotas bajas suponiendo que habrá Niño.** Si el Niño no llega, el cliente paga poco teniendo liquidez ("te pago 100 pudiendo pagar 400"), usa la diferencia en otra cosa que no se evaluó y termina en impago.
- **Lo que interesa a la Caja es que le paguen lo que corresponde cuando el cliente puede pagar.**
- El ajuste por Niño se tiene **"bajo la manga"**: un plan de contingencia que se activa solo si el Niño se presenta, y solo **en las zonas con alta probabilidad de impacto**.
- Temporada típica de lluvias en el norte: **noviembre a marzo o abril**.

### Alerta temprana para créditos nuevos
En una zona con alta probabilidad de impacto, antes de la temporada de riesgo:
1. **Capital de trabajo a plazo corto** (6 a 8 meses) para que el cliente pague el 100 % **antes de las lluvias**.
2. **Un préstamo pequeño durante las lluvias**, para que el negocio sobreviva.
3. **El préstamo normal después de las lluvias.**

"Si sabías que en 6 meses venía el problema, no debiste dar un crédito a 12 meses, o debiste darlo con cuotas chicas en esos meses."

Para **créditos que ya existen**, se usa el plan B adaptado a la zona.

### Quién usa la herramienta
- **Gerente de negocios y gerentes regionales: el usuario más valioso.** Planifican a mediano plazo por zona: por ejemplo, bajar la meta de colocación en los meses de lluvia en Piura, mantenerla en Lima en campañas como Navidad o Fiestas Patrias, y dar más peso a la cobranza en las zonas afectadas.
- **Asesor de negocios:** trabaja el día a día con metas de colocación y no tiene tiempo para análisis. Necesita una vista **mucho más simple**.
- **Cliente:** no es prioritario que vea el cronograma.

### Por qué importa anticiparse
- Cuando el cliente ya no puede pagar, el crédito cae en mora y termina **refinanciado**. Eso daña la **calidad de cartera** de la Caja y el **sistema de incentivos del asesor**.
- Las entidades reaccionan lento. Ejemplo: el programa FAE-Mype durante el Covid pedía RUC, y **la mayoría de microempresarios es informal y no tiene RUC**, así que casi ninguno pudo acceder.

---

## 2. Decisiones para el producto

| # | Decisión | Dónde se aplica |
| --- | --- | --- |
| 1 | **Factores internos en el cronograma base; factores externos solo en el plan B.** El cronograma base se optimiza con la temporada del giro y los ingresos del hogar en el **escenario normal**. El Niño ya no baja las cuotas por adelantado | Optimizador (README 6.4, STACK 6.2) |
| 2 | **Los 3 cronogramas pasan a ser: fijo, estacional y estacional + plan B.** "Estacional" reemplaza a "flexible conservador" | Contrato de la API (README 4) y `contract.py` |
| 3 | **Período de gracia total o parcial** (solo intereses) cuando el perfil tiene meses sin ingreso por el ciclo productivo. Parcial si los otros ingresos del hogar cubren los intereses | Perfil, optimizador |
| 4 | **Capacidad de pago del hogar**: el perfil incluye los otros ingresos del hogar | Perfil, agente LLM |
| 5 | **Cuota acorde a la capacidad**: nueva restricción `c_t ≥ β · E[excedente_t]` en meses con ingreso, para no dejar liquidez ociosa que se desvíe | Optimizador, `.env` (`CAPACITY_BETA`) |
| 6 | **Plan B por zona**: solo se ofrece y activa en zonas con alta probabilidad de impacto, en los meses de lluvias | Plan B (README 6.5) |
| 7 | **Alerta temprana en créditos nuevos**: si el plazo se cruza con la temporada de riesgo en una zona expuesta, se recomienda el plazo máximo para terminar antes de las lluvias. **Es una recomendación al asesor, nunca una negación del crédito** | `POST /schedules` (`early_warning`) |
| 8 | **Vista de planificación regional**: riesgo por zona × mes, cartera expuesta y ajuste sugerido de metas de colocación y peso de cobranza | `GET /planning/zones` (nuevo) |
| 9 | **Vista simple para el asesor**: semáforo de la zona, recomendación de producto y el cronograma. El detalle (P(atraso) por escenario, VP) queda para el análisis | Frontend (aviso al equipo de React) |
| 10 | **No se exige RUC.** El giro y la zona los declara el asesor; SUNAT solo da contexto agregado por zona y rubro. Como SUNAT no ve a los informales, se complementa con Overture/ENAHO si hay tiempo | Reglas (README 1) |
| 11 | **Indicador de éxito**: además de P(atraso) y VP, mostrar **mora y refinanciaciones evitadas** en la cartera | Cartera (README 6.7) |

## 3. Preguntas que quedan abiertas

La [entrevista con el experto financiero](entrevista-experto-financiero.md) respondió algunas y cambió la activación del plan B: **se ofrece y el cliente lo acepta**, nunca se activa solo.

- ~~**Roles:** ¿se agrega `gerente_regional` (y `gerente_negocios`)?~~ Sí: PR #2. Desde el 04/12/2026 quedan dos roles, `asesor` y `gerente`, que cubren a los dos.
- ~~**¿La Caja ofrece período de gracia** en capital de trabajo, o solo en créditos agrícolas?~~ El crédito agrícola se paga al vencimiento (cosecha); el refinanciamiento admite gracia de hasta 3 meses.
- **Umbral de "zona de alta probabilidad"** para el plan B y la alerta temprana (supuesto: `ZONE_ALERT_THRESHOLD=0.30`).
- **Valor de β** (cuota mínima como % del excedente esperado; supuesto: `CAPACITY_BETA=0.30`).
