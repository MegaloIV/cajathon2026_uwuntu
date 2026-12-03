CAJATHON CAJA TRUJILLO 2026 · SOLUTION CONCEPT

# Cuotas que resisten la temporada y el clima

Cronogramas de pago a la medida del negocio, con un plan B pactado que se activa con el aviso oficial del ENFEN.

| DESAFÍO | EQUIPO | FECHA |
| --- | --- | --- |
| NEG-01 | UWUNTU | 24 de noviembre de 2026 Trujillo, La Libertad |

## Contenido

- Resumen
- 1 Problema abordado
- 2 Concepto de solución
- 3 Qué aporta el padrón SUNAT
- 4 Impacto esperado
- 5 Datos: de dónde salen
- 6 Enfoque tecnológico y tecnología preexistente
- 7 Funcionalidad crítica y nivel de desarrollo esperado
- 8 Factibilidad y dependencias
- Preguntas para el product owner
- Referencias

UWUNTU · Propuesta NEG-01 2 / 11

## Resumen

Proponemos un sistema que arma para cada microempresario un cronograma de cuotas que sigue su temporada y que ya trae pactado qué pasa si llega un Niño costero o lluvias fuertes. El sistema no predice "la mejor cuota": pronostica varios caminos posibles para el negocio según la situación climática actual, y optimiza un cronograma que el cliente pueda pagar en todos ellos sin que la Caja pierda valor.

La pieza diferenciadora es el plan B pactado: el contrato incluye desde el inicio un ajuste automático de la cuota que se activa con un aviso oficial (el comunicado del ENFEN). Así el cliente no tiene que pedir una reprogramación cuando ya está en problemas.

Los escenarios climáticos y la exposición de cada zona entran solo en la medida en que el cronograma los necesita. Todo se calibra con datos públicos de La Libertad: el ENFEN, SENAMHI, CENEPRED, el BCRP, el MIDAGRI y el padrón de SUNAT.

El documento sigue los ocho apartados que piden las bases (3.3) para el Solution Concept.

## 1. Problema abordado

La cuota fija le cobra igual al microempresario en su mejor mes que en el peor, y los ingresos en La Libertad no son parejos. La agroexportación, el calzado de El Porvenir, el comercio de campaña y el turismo de playa tienen meses fuertes y meses flojos. Si la cuota cae en un mes flojo, el cliente se atrasa aunque su negocio sea viable en el año.

El clima agrava esto, y hoy es un riesgo activo, no una hipótesis:

- El Niño costero 2026 está en curso. El ENFEN mantiene el estado de alerta y prevé magnitud extraordinaria hasta febrero de 2027, con debilitamiento gradual hasta junio. Para el verano de 2027 anuncia lluvias por encima de lo normal, más intensas en la costa norte (Gestión, 31/10/2026; El Comercio, 28/08/2026).

- Trujillo ya lo vivió en 2017. La quebrada San Ildefonso originó siete huaicos que bajaron desde El Porvenir. La inundación afectó El Porvenir, Florencia de Mora, Trujillo y Víctor Larco (INGEMMET; Andina).

- La respuesta del sistema llega después del golpe. En 2017 la SBS permitió reprogramar de oficio los créditos minoristas en zonas declaradas en emergencia, con el Oficio Múltiple 10250-2017 (BCRP, Reporte de Estabilidad Financiera, mayo 2017). Según Andina, solo las deudas mype reprogramadas por ese Niño sumaron S/ 2491 millones. La reprogramación es reactiva: llega cuando el cliente ya dejó de vender y depende de una declaratoria de emergencia.

En resumen, la Caja no tiene hoy una forma de diseñar el cronograma pensando en la temporada del negocio y en el clima que viene. Por eso termina reaccionando con reprogramaciones masivas.

UWUNTU · Propuesta NEG-01 3 / 11

## 2. Concepto de solución

Es un asistente para el analista de crédito que, durante la evaluación, propone tres cronogramas y muestra cuánto riesgo tiene cada uno en los escenarios climáticos que hoy son posibles. Tiene cuatro piezas:

1. Escenarios según la situación actual. Parte del último comunicado del ENFEN (estado de alerta, magnitud esperada) y del pronóstico de lluvias. Con eso asigna probabilidades a cuatro caminos: año normal, lluvias fuertes, Niño fuerte y Niño extraordinario. Si el ENFEN cambia el estado, las probabilidades se actualizan solas.

2. Pronóstico del flujo del negocio en cada camino. Combina tres cosas: la temporada típica del giro en La Libertad, lo que el cliente cuenta en la visita y la exposición de su zona y de sus proveedores (ver el apartado 3). El resultado no es un solo número por mes, sino cientos de trayectorias simuladas.

3. Optimizador del cronograma. Reparte las cuotas para que el cliente pueda pagar en todos los caminos, no solo en el promedio, con estas reglas:

   - La Caja recibe al menos el mismo valor presente que con cuota fija.

   - Ninguna cuota pasa de un porcentaje del excedente proyectado de ese mes.

   - Siempre hay una cuota mínima, para mantener el hábito de pago.

   - El costo total para el cliente no sube más de un tope fijado por la Caja.

4. Plan B pactado desde el inicio. El contrato incluye un ajuste que se activa con un disparador objetivo y público: el ENFEN declara alerta o la zona entra en estado de emergencia. Durante esos meses la cuota baja al mínimo, y la diferencia se recupera después, en los meses fuertes del giro. El cliente no tiene que pedir nada ni esperar una norma de emergencia.

```text
       Estado del ENFEN  ──────────────────▶  Escenarios  ─────────────▶  Flujo simulado  ─────────▶  Optimizador
          alerta y lluvias                  cuatro caminos                mil trayectorias          cuotas robustas
               ┊                                                                ▲                          │
               ┊                                                                │                          ▼
               ┊
               ┊
                                                                  Datos del cliente y su zona      Tres cronogramas
                                                                    perfil de la visita (con IA)       fijo, flexible y
                                                                rubro y peligro: SUNAT, CENEPRED    flexible con plan B
               ┊                                                                                           │
               ┊                                                                                           ▼
               ┊
               ┊
                         mismo aviso, durante el crédito            Plan B pactado                 El analista decide
               └╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌▶
                                                             si hay alerta durante el crédito,      y explica al cliente
                                                                 la cuota baja al mínimo
```

Figura 1. Flujo de la propuesta. El ENFEN entra dos veces: al diseñar la cuota y, después, para activar el plan B.

Arriba se diseña el cronograma en la evaluación. La línea punteada es el plan B: el mismo aviso del ENFEN lo activa después, mientras el crédito está vigente.

UWUNTU · Propuesta NEG-01 4 / 11

Por qué no es "un modelo que predice la mejor cuota". No hay datos históricos con la respuesta correcta, porque casi todos los créditos se pagaron con cuota fija. Un modelo supervisado aprendería a repetir la cuota fija. Por eso usamos IA donde sí hay señal (pronosticar el flujo y simular escenarios) y optimización matemática para decidir el cronograma.

En la visita, el analista:

1. Elige el giro y la zona del negocio.

2. Conversa con el cliente; un agente de IA convierte la conversación en el perfil de meses fuertes, flojos y gastos fijos.

3. Recibe tres cronogramas: el fijo, uno flexible conservador y uno flexible con plan B. Cada uno muestra su probabilidad de atraso en cada escenario y el valor presente para la Caja.

4. La decisión es del analista; el sistema le da una explicación en lenguaje simple para el cliente.

## 3. Qué aporta el padrón SUNAT

El padrón no describe a los clientes, sino la economía formal que los rodea, y eso permite ver el riesgo de contagio por proveedores. El padrón reducido RUC es público y se actualiza a diario, pero solo trae dirección para las empresas (RUC 20). Los microempresarios con RUC 10 no tienen ubicación. Por eso lo usamos solo por zona y por rubro, nunca para identificar personas.

Un primer cálculo con el padrón descargado el 24/11/2026 (empresas activas de Trujillo metropolitano, rubro estimado por palabras del nombre):

| Distrito | Empresas activas | Del rubro cuero y calzado | Proporción |
| --- | --- | --- | --- |
| El Porvenir | 2131 | 58 | 2,7 % |
| Florencia de Mora | 940 | 9 | 1,0 % |
| La Esperanza | 3245 | 18 | 0,6 % |
| Trujillo (Cercado) | 21 453 | 22 | 0,1 % |

El Porvenir concentra el calzado formal unas 26 veces más que el Cercado, y es el distrito por donde bajaron los huaicos de 2017. Así se usa la data:

- Contagio por cadena de proveedores. Un zapatero de Alto Trujillo puede no inundarse, pero si el huaico para a las curtiembres y proveedores de suelas de El Porvenir, su ingreso cae igual. El escenario de cada cliente considera la exposición de su zona y la de su rubro proveedor.

- Temporada por defecto de la zona. Cuando el cliente no sabe describir sus meses, se usa el perfil del rubro que domina en su zona.

- Exposición acumulada de la Caja. Al cruzar empresas por zona con los mapas de peligro de CENEPRED, se ve qué parte de la actividad formal queda en zonas inundables. Eso le muestra a la Caja si está concentrando cartera en un mismo riesgo.

- Antigüedad aproximada. El número de RUC es correlativo: las empresas más nuevas reciben escenarios con más dispersión.

UWUNTU · Propuesta NEG-01 5 / 11

Una señal que no sirve tal cual es la proporción de empresas dadas de baja. Está entre 65 % y 72 % en casi todos los distritos, así que no distingue zonas. Solo serviría comparando descargas del padrón en distintas fechas.

## 4. Impacto esperado

La evidencia experimental indica que la flexibilidad bien diseñada baja la mora en vez de subirla. Nuestro aporte es hacerla específica para cada giro y preparada para el clima:

- Bangladesh, BRAC: a los clientes se les permitió postergar hasta dos cuotas en un crédito de 12 meses. Tuvieron menos incumplimiento y mejores resultados en sus negocios, con efectos mayores en los clientes más pequeños (Battaglia, Gulesci y Madestam, Review of Economic Studies, 2024).

- Norte de Bangladesh: un crédito ajustado a la temporada agrícola no aumentó los problemas de pago frente al crédito tradicional (Shonchoy y Kurosaki, IDE Discussion Paper 460, 2014).

- Perú, Piura: ya hubo un seguro contra El Niño basado en la temperatura del mar, diseñado para proteger la cartera de una microfinanciera (Collier y Skees, Natural Hazards, 2012). Según un documento de la CMNUCC, Caja Nuestra Gente lo usó para cubrir 585 créditos agrícolas. Nuestro plan B usa la misma idea de disparador objetivo, pero dentro del cronograma y sin una prima de seguro.

Para la Caja:

- Menos clientes en atraso en la temporada de lluvias 2027 y menos reprogramaciones masivas después.

- El mismo valor presente que con cuota fija, garantizado por construcción en el optimizador.

- Una vista de cuánta cartera está expuesta a un mismo evento.

- Un producto distinto para ofrecer en pleno año Niño.

Para el cliente:

- Cuotas que caen en sus meses fuertes.

- Si llega el golpe, un alivio automático pactado de antemano, sin tener que pedirlo. Cómo afecta su calificación es una de las preguntas al product owner.

- Menos riesgo de terminar pidiendo dinero informal para pagar la cuota.

Una advertencia que tomamos en serio: un estudio con un prestamista colombiano encontró que la flexibilidad puede debilitar la disciplina de pago en clientes nuevos (NBER w30634). Por eso hay cuota mínima siempre y el plan B se activa solo con un disparador externo, nunca porque el cliente lo pida.

Las cifras concretas para la Caja (atraso evitado, valor presente) se medirán en la simulación del apartado 7. No las adelantamos aquí.

## 5. Datos: de dónde salen

Casi todos los datos de clima, territorio y economía regional son públicos y gratuitos. Solo el historial de clientes depende de los datos sintéticos que entregue la Caja.

UWUNTU · Propuesta NEG-01 6 / 11

| Fuente | Qué aporta | Formato y acceso |
| --- | --- | --- |
| Comunicados oficiales del ENFEN | Estado de alerta, magnitud prevista, pronóstico de lluvias. Es el disparador del plan B | PDF periódico, público |
| ICEN, Instituto Geofísico del Perú | Serie histórica del índice costero de El Niño, para calibrar la probabilidad de cada escenario | Serie mensual; ubicar el archivo vigente |
| SENAMHI PISCO, lluvia grillada | Lluvia mensual desde 1981 por punto del mapa, para ver qué pasó en cada zona en 1998, 2017 y 2023 | Grilla NetCDF, descarga libre |
| CENEPRED, SIGRID | Mapas de susceptibilidad a inundaciones y huaicos | Capas geográficas, descarga libre |
| INGEMMET, estudio de la quebrada San Ildefonso | Zonas afectadas en 2017 y peligro geológico en Trujillo | PDF |
| BCRP, síntesis mensual de La Libertad y BCRPData | Actividad mensual por sector (agro, manufactura, comercio), para la temporada de cada giro | PDF mensual y series descargables |
| MIDAGRI, SIEA | Calendario de siembras y cosechas y producción agrícola mensual de la región | Tablas descargables |
| INEI, microdatos ENAHO | Ingresos de trabajadores independientes por oficio y mes de encuesta; falta comprobar si el tamaño de muestra alcanza para La Libertad | Microdatos, descarga libre |
| SUNAT, padrón reducido RUC | Empresas activas por zona y rubro (apartado 3) | Archivo diario; ya descargado el 24/11/2026 |
| Overture Maps | Ubicación de negocios visibles en el mapa, para completar donde SUNAT no llega | Datos abiertos; versión del 18/11/2026 ya descargada |
| Datos sintéticos de la Caja | Historial de pagos, condiciones de crédito, giro y zona del cliente | Los entrega la organización |

Los datos sintéticos de clientes los calibramos con la temporada y los golpes reales de estas fuentes. Así la simulación refleja ciclos de Trujillo y no valores inventados.

## 6. Enfoque tecnológico y tecnología preexistente

Combinamos tres técnicas: modelos probabilísticos para pronosticar, simulación para generar escenarios y optimización para decidir. El modelo de lenguaje solo conversa y explica; no decide la cuota.

- Escenarios climáticos. La probabilidad de cada camino se calibra con la historia del ICEN y se actualiza con el estado vigente del ENFEN. La magnitud del golpe por sector se estima con los años análogos (1998, 2017, 2023) en las series del BCRP y la lluvia de PISCO.

- Pronóstico del flujo. Un modelo jerárquico bayesiano por giro y zona. Cuando el cliente da poca información, el modelo se apoya en el perfil de su giro; cuando da más, se ajusta a él. La salida es una distribución, no un número.

- Simulación Monte Carlo. Unas mil trayectorias de ingresos por cliente y escenario.

- Optimización del cronograma. Es programación estocástica con restricciones de probabilidad. Un ejemplo de regla: la probabilidad de que la cuota supere el excedente del mes no pasa de un umbral que fija la Caja. Se resuelve en segundos.

  UWUNTU · Propuesta NEG-01 7 / 11

- Agente conversacional. Convierte lo que el cliente cuenta en un perfil estructurado (meses fuertes, flojos y gastos fijos), y luego explica el cronograma en palabras simples. No recibe nombres ni documentos del cliente.

- Interfaz. Una aplicación web para el analista, usable desde el celular en la visita.

Tecnología preexistente y su titularidad, como pide la sección 8.3 de las bases:

| Componente | Uso | Titular y licencia |
| --- | --- | --- |
| Python, pandas, DuckDB | Procesar los datos | Comunidades de código abierto (BSD-3 y MIT) |
| SciPy, CVXPY u OR-Tools | Optimizador | Código abierto (BSD-3 y Apache 2.0) |
| PyMC | Modelo bayesiano | Código abierto (Apache 2.0) |
| Streamlit, Leaflet | Interfaz y mapas | Código abierto (Apache 2.0 y BSD-2) |
| Modelo de lenguaje por API | Agente conversacional | Proveedor comercial, uso por suscripción |
| Cruce SUNAT, Overture y población por distrito, y mapa de negocios | Base territorial del apartado 3 | Equipo UWUNTU, hecho en la fase de diseño (24/11/2026) |

## 7. Funcionalidad crítica y nivel de desarrollo esperado

Funcionalidad crítica: el analista ingresa giro, zona, monto, plazo y la conversación con el cliente. En menos de un minuto recibe tres cronogramas, con la probabilidad de atraso de cada uno en cada escenario climático y el valor presente para la Caja. Esta es la pieza que debe funcionar en vivo, porque las bases (5.2) exigen al menos 3 sobre 5 en la funcionalidad crítica para optar a premio.

Lo que mostraremos en la final (3 y 4 de diciembre):

1. Un cliente de ejemplo, un taller de calzado en El Porvenir, desde la conversación hasta los tres cronogramas.

2. El cambio de estado del ENFEN: al pasar de "no activo" a "alerta", las probabilidades y los cronogramas se recalculan en pantalla.

3. La prueba con toda la cartera sintética: el mismo grupo de clientes con cuota fija, con cuota flexible y con flexible más plan B. Se compara el porcentaje que cae en atraso en el escenario Niño y el valor presente que recibe la Caja en cada caso.

4. El mapa de exposición: qué parte de la cartera depende de zonas y rubros proveedores en peligro de inundación.

Nivel de desarrollo esperado: un prototipo funcional con los datos públicos reales ya cargados y los datos sintéticos de la Caja.

Fuera de alcance:

- La integración con los sistemas de la Caja.

- La redacción legal de la cláusula del plan B.

- La validación con clientes reales, que sería el siguiente paso con un piloto.

UWUNTU · Propuesta NEG-01 8 / 11

## 8. Factibilidad y dependencias

Se puede construir en los dos días del hackathon porque los datos públicos se descargan y procesan antes. Las técnicas (simulación, optimización lineal y estocástica, modelos bayesianos) son estándar y tienen librerías maduras. Lo más difícil es calibrar el golpe de cada escenario por giro. Si el tiempo no alcanza, se usan perfiles de temporada simples por giro y tres escenarios en lugar de cuatro, y la funcionalidad crítica sigue igual.

Dependencias:

- Datos sintéticos de la Caja que incluyan giro y zona del cliente, además del historial de pagos.

- Saber cómo trata la SBS y la política de la Caja un ajuste pactado desde el inicio.

- Acceso a internet en el hub para consultar el estado del ENFEN y el modelo de lenguaje. Hay respaldo con datos guardados.

Riesgos y salvaguardas:

| Riesgo | Salvaguarda |
| --- | --- |
| Sobreendeudamiento | Tope de cuota frente al excedente del mes. El plan B no aumenta el monto prestado ni abre crédito nuevo |
| Que la Caja pierda rentabilidad | El valor presente nunca queda por debajo de la cuota fija, por construcción. Hay tope al costo total para el cliente |
| Pronóstico equivocado | Se trabaja con escenarios y rangos, no con un solo número. La decisión siempre es del analista |
| Que el cliente pierda disciplina de pago | Siempre hay cuota mínima. El plan B se activa solo con un disparador externo, nunca a pedido |
| Que el disparador nacional no refleje lo que pasa en la zona | El estado del ENFEN se combina con la declaratoria de emergencia de la zona y la lluvia local de PISCO |
| Discriminar zonas expuestas | La exposición sirve para diseñar el cronograma, nunca para negar el crédito |
| Privacidad | El agente no recibe nombres ni documentos. SUNAT se usa solo agregado por zona y rubro |

UWUNTU · Propuesta NEG-01 9 / 11

## Preguntas para el product owner

Son tres, porque cada respuesta cambia lo que se construye. Lo demás se puede resolver con supuestos razonables.

1. ¿Los datos sintéticos de NEG-01 traerán el giro y la zona (al menos el distrito) de cada cliente, junto con su historial de pagos mes a mes? Sin zona no hay escenarios climáticos por cliente; sin giro no hay temporada. Si no vienen, hay que generarlos nosotros y explicarlo en la demo.

2. Un ajuste de cuota pactado en el contrato desde el inicio, que se activa con un disparador objetivo (alerta del ENFEN o declaratoria de emergencia), ¿la Caja y la SBS lo tratarían como condición original del crédito o como reprogramación? De esto depende si el plan B es viable tal como está o si hay que presentarlo como una reprogramación preaprobada, con su efecto en provisiones y en la calificación del cliente.

3. ¿Con qué indicador juzgarían ustedes que un cronograma es mejor que otro: mora a 30 días, pérdida esperada, valor presente o retención del cliente? El optimizador y la comparación de la demo se construyen alrededor de ese indicador.

UWUNTU · Propuesta NEG-01 10 / 11

## Referencias

Consultadas el 24/11/2026. Las bases y las notas de Gestión y El Comercio se leyeron completas. Las demás se ubicaron por búsqueda y conviene abrirlas una vez antes de enviar.

### Evidencia sobre cuotas flexibles y seguros

Battaglia, M., Gulesci, S. y Madestam, A. (2024). Repayment Flexibility and Risk Taking: Experimental Evidence from Credit Contracts. Review of Economic Studies, 91(5), 2635-2675.

<https://econpapers.repec.org/RePEc:oup:restud:v:91:y:2024:i:5:p:2635-2675.>

Shonchoy, A. y Kurosaki, T. (2014). Impact of Seasonality-adjusted Flexible Microcredit on Repayment and Food Consumption. IDE Discussion Paper 460.

<https://www.ide.go.jp/English/Publish/Reports/Dp/460.html>

NBER Working Paper w30634, sobre flexibilidad en clientes nuevos de un prestamista colombiano.

<https://www.nber.org/system/files/working_papers/w30634/w30634.pdf>

Collier, B. y Skees, J. (2012). Increasing the resilience of financial intermediaries through portfolio-level insurance against natural disasters. Natural Hazards, 64(1), 55-72.

<https://econpapers.repec.org/RePEc:spr:nathaz:v:64:y:2012:i:1:p:55-72>

GIZ y CMNUCC. Seguro contra El Niño para microcrédito agrícola en Perú.

<https://unfccc.int/files/adaptation/cancun_adaptation_framework/loss_and_damage/application/pdf/giz_1.pdf>

### El Niño costero, 2017 y 2026

Gestión (31/10/2026). El Niño mantendrá intensidad hasta febrero de 2027.

<https://gestion.pe/peru/el-nino-mantendra-intensidad-hasta-febrero-de-2027-que-regiones-tendran-mas-lluvias-noticia/>

El Comercio (28/08/2026). ENFEN mantiene alerta y prevé magnitud extraordinaria.

<https://elcomercio.pe/peru/fenomeno-el-nino-enfen-mantiene-alerta-y-preve-magnitud-extraordinaria-hasta-enero-de-2027-ultimas-noticia/>

Comunicados oficiales del ENFEN.

<https://www.gob.pe/institucion/senamhi/colecciones/1308-comunicados-enfen>

INGEMMET. Estudio de peligros de la quebrada San Ildefonso.

<https://app.ingemmet.gob.pe/biblioteca/pdf/Repo-1937-31.pdf>

Andina. Trujillo: inician trabajos de descolmatación en la quebrada San Ildefonso.

<https://andina.pe/agencia/noticia-trujillo-inician-trabajos-descolmatacion-la-quebrada-san-ildefonso-772361.aspx>

BCRP (mayo 2017). Reporte de Estabilidad Financiera, recuadro 2.

<https://www.bcrp.gob.pe/docs/Publicaciones/Reporte-Estabilidad-Financiera/2017/Mayo/ref-mayo-2017-recuadro-2.pdf>

Andina. SBS: reprogramación de deudas de mypes por Niño suman S/ 2491 millones.

<https://andina.pe/ingles/noticia-sbs-reprogramacion-deudas-mypes-nino-suman-s-2491-millones-671184.aspx>

### Datos

Las fuentes de datos con sus enlaces están en la tabla del apartado 5.

### Concurso

Caja Trujillo. Bases de Cajathon 2026, secciones 3.3, 3.4, 5.2 y 8.3.

<https://cajathon.cajatrujillo.com.pe/bases/>

UWUNTU · Propuesta NEG-01 11 / 11
