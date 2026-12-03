# Guion · Conversación con experto del sector financiero

**Equipo UWUNTU · Desafío NEG-01 · Cajathon Caja Trujillo 2026**
Duración estimada: **20 minutos** (unos 8 de presentación, 10 de preguntas y 2 de cierre)

> **Ya se hizo la conversación.** Resumen y decisiones en [entrevista-experto-financiero.md](entrevista-experto-financiero.md). Ojo: el experto pidió que el plan B **no** se active automáticamente (3.4): se ofrece y el cliente lo acepta.

> Los montos del ejemplo del zapatero son **ilustrativos**, para que se entienda la idea. No son resultados del sistema ni datos de clientes reales.

---

## 1. Presentación y contexto (1 min)

> "Hola, somos el equipo UWUNTU. Participamos en la **Cajathon 2026**, el hackathon de Caja Trujillo, en el desafío **NEG-01**: cómo diseñar los cronogramas de pago de los créditos a microempresarios.
>
> Ya tenemos la idea diseñada y estamos construyendo un prototipo. Pero hay decisiones financieras y regulatorias que no queremos inventar, y por eso lo buscamos a usted. Primero le explicamos en unos minutos el problema y nuestra propuesta, y después le hacemos preguntas puntuales."

---

## 2. El problema (2 min 30 s)

### 2.1 La cuota fija no sigue la temporada del negocio

> "Hoy, cuando un microempresario saca un crédito, normalmente paga una **cuota fija**: el mismo monto todos los meses.
>
> El problema es que **sus ingresos no son iguales todos los meses**. En La Libertad casi todos los negocios tienen temporadas:
> - la **agroexportación** depende de las cosechas;
> - los **talleres de calzado de El Porvenir** venden fuerte en campañas como la escolar o Navidad y flojo el resto del año;
> - el **comercio** vive de campañas como Fiestas Patrias o Navidad;
> - el **turismo de playa** se concentra en el verano.
>
> Le pongo un ejemplo. Un zapatero de El Porvenir saca **S/ 15,000 a 12 meses**, con una cuota fija de unos **S/ 1,465**. En sus meses buenos le quedan libres, después de sus gastos, unos S/ 3,000, y paga sin problema. En sus meses flojos le quedan S/ 900, así que **no le alcanza para la cuota y se atrasa**.
>
> Visto en todo el año, su negocio es viable y gana lo suficiente para pagar el crédito. Se atrasa solo porque la cuota cae en el mes equivocado."

### 2.2 El clima lo empeora, y hoy es un riesgo real

> "Encima está el clima. El **ENFEN** es la comisión oficial del Estado que vigila **El Niño costero**: el calentamiento del mar frente a nuestra costa, que trae lluvias fuertes al norte. Cuando llueve fuerte en Trujillo bajan **huaicos**, que son avalanchas de lodo y piedras por las quebradas secas.
>
> Hoy hay **un Niño costero en curso**. El ENFEN mantiene el estado de **alerta**, prevé magnitud **extraordinaria hasta febrero de 2027** y anuncia lluvias por encima de lo normal para el verano, más intensas en la costa norte.
>
> Trujillo ya vivió esto en **2017**: de la quebrada San Ildefonso bajaron **siete huaicos** que inundaron El Porvenir, Florencia de Mora, Trujillo y Víctor Larco. Justamente **El Porvenir es donde se concentra el calzado**. Según nuestro cruce con el padrón de SUNAT, ahí hay unas 26 veces más empresas de calzado, en proporción, que en el Cercado.
>
> Cuando eso pasa, el negocio **deja de vender**: el taller se inunda, las calles se cortan o los proveedores paran. A veces el negocio no se inunda, pero su proveedor sí. Un zapatero de Alto Trujillo puede no mojarse, pero si las curtiembres de El Porvenir paran, igual se queda sin cuero."

### 2.3 La respuesta actual llega tarde

> "¿Qué se hizo en 2017? La SBS permitió **reprogramar** los créditos en las zonas declaradas en emergencia. Solo las deudas mype reprogramadas por ese Niño sumaron **S/ 2,491 millones**.
>
> El problema es que la reprogramación es **reactiva**:
> - llega **después** de que el cliente ya dejó de vender;
> - depende de que el Estado **declare la emergencia**;
> - obliga a reprogramar **en masa**, todo a la vez.
>
> En resumen: **hoy la Caja no tiene forma de diseñar el cronograma pensando en la temporada del negocio ni en el clima que viene**. Por eso termina reaccionando cuando el problema ya ocurrió."

---

## 3. La solución que proponemos (3 min 30 s)

### 3.1 La idea en una frase

> "Proponemos una herramienta para el **analista de crédito**. Durante la evaluación arma para cada cliente un cronograma que **sigue la temporada de su negocio** y que **ya trae pactado qué pasa si llega El Niño**."

### 3.2 Qué ve el analista

> "En la visita, el analista:
> 1. **Elige el giro y la zona** del negocio. Por ejemplo: calzado, El Porvenir.
> 2. **Conversa con el cliente** como siempre: cuáles son sus meses buenos, cuáles los malos y cuánto gasta fijo. Un asistente de inteligencia artificial convierte esa conversación en un perfil ordenado. No recibe nombres ni documentos.
> 3. **Ingresa monto y plazo**, y en menos de un minuto recibe **tres cronogramas** para comparar.
> 4. **Decide él.** El sistema le da además una explicación en palabras simples para el cliente."

**Lo que vería el analista** (números ilustrativos):

| Cronograma | Cómo son las cuotas | Probabilidad de atraso si el año es normal | Si llega un Niño fuerte | Valor para la Caja |
| --- | --- | --- | --- | --- |
| **Fijo** | S/ 1,465 todos los meses | 4 % | 27 % | Igual que hoy |
| **Flexible** | Más alta en meses buenos, más baja en flojos | 2 % | 18 % | No menor al fijo |
| **Flexible + plan B** | Como el flexible, más el ajuste automático | 2 % | 9 % | No menor al fijo |

### 3.3 Cómo calcula los cronogramas (sin tecnicismos)

> "Por dentro hay cuatro pasos:
>
> **1. ¿Qué tan probable es cada tipo de año?** El sistema lee el último comunicado del ENFEN y reparte probabilidades entre cuatro caminos posibles: **año normal, lluvias fuertes, Niño fuerte y Niño extraordinario**. Si mañana el ENFEN cambia su aviso, las probabilidades se recalculan solas.
>
> **2. ¿Cuánto venderá el negocio en cada camino?** Con la temporada típica del giro en La Libertad (datos del BCRP y del Ministerio de Agricultura), lo que contó el cliente y qué tan expuestos a inundaciones están su zona y sus proveedores (mapas de CENEPRED y padrón de SUNAT), el sistema **imagina unas mil versiones posibles del próximo año** del negocio. No da un solo número; da un rango de lo que podría pasar.
>
> **3. ¿Cómo reparto las cuotas?** Un optimizador matemático busca la combinación de cuotas que el cliente **pueda pagar en casi todas esas versiones**, no solo en la promedio. Tiene cuatro reglas:
> - la Caja recibe **al menos el mismo valor** que con la cuota fija;
> - ninguna cuota pasa de un **porcentaje de lo que le queda libre** al cliente ese mes;
> - siempre hay una **cuota mínima**, para que no pierda el hábito de pagar;
> - lo que paga el cliente **en total** no sube más de un **tope** que fija la Caja.
>
> **4. El plan B, pactado desde el día uno.** Es la parte nueva. El contrato dice desde el inicio: *'si el ENFEN declara alerta o tu zona entra en estado de emergencia, tu cuota baja al mínimo durante esos meses, y la diferencia la pagas después, en tus meses fuertes'*."

### 3.4 El plan B con el ejemplo del zapatero

> "Supongamos que en febrero de 2027 el ENFEN declara alerta y llueve fuerte en Trujillo:
> - **Sin plan B:** el zapatero no vende, no paga los S/ 1,465 y cae en mora. Después hay que esperar la declaratoria de emergencia y una reprogramación masiva.
> - **Con plan B:** el aviso del ENFEN activa el ajuste **automáticamente**. Su cuota baja al mínimo, por ejemplo S/ 300, mientras dura la alerta, y lo que dejó de pagar se reparte en sus siguientes meses fuertes. **No tiene que pedir nada**, no hay trámite y el contrato ya lo decía.
>
> El disparador es **externo y público**: lo decide el ENFEN o el Estado, nunca el cliente. Así evitamos que alguien lo use para dejar de pagar."

### 3.5 Lo que la herramienta NO hace

> "Para que quede claro:
> - **No reemplaza al analista**: él decide qué cronograma ofrecer.
> - **La inteligencia artificial no decide la cuota**: solo ordena la conversación y explica el resultado. La cuota sale de reglas matemáticas que la Caja puede auditar.
> - **No sirve para negar créditos**: que una zona sea de riesgo se usa para diseñar mejor el cronograma, no para rechazar al cliente.
> - **No presta más plata**: el plan B mueve cuotas en el tiempo, pero no aumenta el monto ni abre un crédito nuevo."

### 3.6 Por qué creemos que funciona

> "Hay evidencia de que la flexibilidad bien diseñada **baja** la mora en vez de subirla:
> - En **Bangladesh**, con la microfinanciera BRAC, a los clientes se les permitió postergar hasta dos cuotas y **incumplieron menos**.
> - En **Piura** ya existió un **seguro contra El Niño** basado en la temperatura del mar, para proteger la cartera de una microfinanciera. Nuestro plan B usa la misma idea de disparador objetivo, pero dentro del cronograma y sin cobrar una prima.
>
> Y tomamos en cuenta un riesgo: un estudio en Colombia encontró que la flexibilidad puede **debilitar la disciplina** de clientes nuevos. Por eso siempre hay cuota mínima y el plan B solo se activa con un aviso externo."

---

## 4. Para qué lo necesitamos (30 s)

> "La parte técnica la tenemos resuelta. Lo que no podemos inventar son tres cosas:"

| Tema | Por qué importa |
| --- | --- |
| **Cómo valora la Caja un cronograma** | Nuestra regla central es que la Caja no pierda valor. Si descontamos a la misma TEA del crédito, cualquier cronograma da el mismo valor y la regla no protege nada. Necesitamos saber con qué tasa y si se incluye la pérdida esperada. |
| **Cómo lo trataría la SBS** | Si el plan B cuenta como reprogramación, cambian las provisiones y la calificación del cliente, y el producto pierde sentido. |
| **Los parámetros reales** | Topes de cuota, cuota mínima y costo máximo. Con los valores que usa la Caja, la demo es creíble; con valores inventados, no. |

---

## 5. Preguntas

### Valoración y rentabilidad
1. Para comparar dos cronogramas del mismo crédito, ¿con qué tasa descuentan: la TEA del crédito, el costo de fondeo o el costo de capital de la Caja?
2. ¿Incluyen la pérdida esperada (probabilidad de mora × pérdida) al evaluar si un cronograma es rentable?
3. ¿Qué indicador usarían para decir que un cronograma es mejor que otro: mora a 30 días, pérdida esperada, valor presente o retención del cliente?

### Regulación
4. Un ajuste de cuota pactado en el contrato desde el inicio, que se activa con un disparador objetivo (alerta ENFEN o declaratoria de emergencia), ¿se trataría como condición original del crédito o como reprogramación?
5. Si fuera reprogramación, ¿qué efecto tendría en provisiones y en la calificación del cliente? ¿Ayudaría presentarlo como "reprogramación preaprobada"?
6. ¿Hay alguna restricción para cronogramas con cuotas desiguales (por ejemplo, en la TCEA o en la información al cliente)?

### Evaluación del crédito
7. En la evaluación actual, ¿cuál es la relación máxima cuota/excedente que aceptan?
8. ¿Qué información recoge hoy el analista en la visita: flujo de caja, excedente familiar, gastos del hogar? Queremos que nuestro perfil tenga la misma forma.
9. ¿Cuánto más podría pagar el cliente en total frente a la cuota fija sin que el producto deje de ser atractivo?

### Producto
10. ¿La Caja ya ofrece cronogramas estacionales o periodos de gracia en algún producto, por ejemplo en crédito agrícola? ¿Cómo les ha ido?
11. Desde su experiencia, ¿un analista usaría esto en la visita o lo vería como trabajo extra?

---

## 6. Cierre (30 s)

> "Muchas gracias. Con esto vamos a ajustar las reglas del optimizador y los parámetros del prototipo. ¿Le podemos escribir si nos surge alguna duda durante el hackathon?"

---

### Notas para quien conduce
- Si hay poco tiempo, priorizar las preguntas **1, 4 y 7**.
- Versión corta de la presentación (unos 4 min): decir 2.1, 2.2 y 2.3 resumidos, mostrar la tabla de 3.2 y contar el ejemplo del plan B (3.4). Las secciones 3.5 y 3.6 se pueden saltar.
- Al mostrar la tabla de 3.2, **decir en voz alta que los números son ilustrativos**.
- Las temporadas del calzado (campaña escolar, Navidad) son un ejemplo. Si el experto conoce el rubro, preguntarle cuáles son sus meses reales.
- Anotar las respuestas textuales: van directo a los parámetros del backend (`.env`) y a la sección 10 del README.
- No pedir datos de clientes reales ni información confidencial de la Caja.
