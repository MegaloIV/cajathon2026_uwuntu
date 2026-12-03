# Fuentes de datos para el ETL

**Para:** Jeffry · **De:** Matías (motor)

Hoy el motor corre con un `DataContext` **sintético** (`backend/tests/conftest.py`). Todos sus números son inventados para poder programar. En la demo, cada número tiene que salir de una fuente que podamos nombrar si el jurado pregunta "¿de dónde sale este 40 %?".

Este documento dice, **campo por campo del `DataContext`**, de dónde sacar el dato, cómo calcularlo y qué usar si no llega a tiempo. El motor no cambia: solo lee lo que tú armes en `app/datasets/context.py`.

> **URLs:** las marcadas con ✅ salen de la propuesta o son portales conocidos. Las marcadas con ⚠️ hay que comprobarlas antes de escribir el script.

---

## 1. Resumen

| Campo del `DataContext` | Fuente principal | Script | Bloque | Si no llega a tiempo |
| --- | --- | --- | --- | --- |
| `seasonality` | BCRP (series de La Libertad por sector) + MIDAGRI | `bcrp_sectors.py`, `midagri_calendar.py` | 1 | Series nacionales por sector (INEI/BCRP) |
| `base_probabilities` | ICEN (IGP) | `icen.py` | 1 | Tabla fija documentada como supuesto |
| `enfen_adjustment` | Comunicados ENFEN | `enfen_bulletins.py` ✅ | 1 | Multiplicadores fijos documentados |
| `zone_exposure` | CENEPRED / SIGRID (escenario de riesgo FEN) + Overture | `cenepred.py` ✅ | 2 | Exposición por defecto; zonas de 2017 (INGEMMET) en alta |
| `zone_monthly_risk` | NASA POWER (en vez de SENAMHI PISCO) + exposición | `zone_monthly_risk.py` ✅ | 2 | Noviembre a abril fijo × exposición |
| `shock` | BCRP (años análogos 1998, 2017, 2023) | `shock_analogs.py` ✅ | 2 | Tabla fija documentada como supuesto |
| `supplier_business_type` | Padrón SUNAT + tabla manual | `sunat_registry.py` | 3 | Cada giro es su propio proveedor |
| Catálogo de giros y zonas | Padrón SUNAT (descargado el 03/12/2026) y límites distritales HDX COD-AB + OSM | `districts.py`, `sunat_registry.py` ✅ | 1 | — |
| Variabilidad del ingreso (σ) | BCRP / ENAHO / datos de la Caja | `income_variability.py` (nuevo) | 2 | Constantes actuales de `simulation.py` |

---

## 2. Detalle por campo

### 2.1 `seasonality`: 12 factores por giro (promedio 1.0)
**Fuentes:**
- **BCRP**: *Síntesis de Actividad Económica de La Libertad* (mensual, sucursal Trujillo) y **BCRPData** ✅ `https://estadisticas.bcrp.gob.pe/estadisticas/series/`. Tiene series regionales mensuales por sector (agropecuario, pesca, minería, etc.) y API para descargarlas.
- **MIDAGRI SIEA** ⚠️ `https://siea.midagri.gob.pe/`: calendario de siembras y cosechas y producción mensual por cultivo en La Libertad. Sirve para los giros agrícolas.
- **MINCETUR** ⚠️ (estadísticas de turismo): arribos y pernoctaciones mensuales en La Libertad, para turismo de playa.
- Para comercio, si no hay serie regional: el índice mensual del sector comercio de INEI (*Producción Nacional*) ⚠️, aclarando que es nacional.

**Cálculo:**
1. Tomar al menos 5 años de serie mensual. **Excluir los años de Niño** (1998, 2017, 2023) para quedarse con la temporada de un año normal.
2. Dividir cada mes entre el promedio móvil de 12 meses centrado (quita la tendencia).
3. Promediar por mes calendario y normalizar para que los 12 factores promedien 1.0.
4. Cada giro del catálogo SUNAT usa la serie de su sector (`business_type_sector`).

**Salida:** `business_seasonality.parquet` (`business_type`, `month`, `factor`, `source`, `series_id`).

**Resultado (03/12/2026, `scripts/bcrp_sectors.py`):**
- **BCRPData no tiene índices mensuales por sector de La Libertad.** De la región solo publica turismo (hasta 2019), agroexportación (hasta 2022), pesca industrial, minería, electricidad e impuestos. La *Síntesis* de la sucursal Trujillo está detrás de una protección antibots y no se puede bajar por script. Por eso se usó el respaldo de la tabla 1: series **nacionales** por sector, y de La Libertad solo `tourism` y `agroexport`. Cada fila dice su `geography`.
- **15 sectores:** `agriculture`, `livestock`, `agroexport`, `fishing`, `manufacturing`, `footwear`, `apparel`, `bakery`, `furniture`, `printing`, `metalworking`, `construction`, `retail`, `services`, `tourism`. Ese id va en `business_types.bcrp_sector`. Las series completas quedan en `bcrp_series.parquet` para `shock_analogs.py` (§2.6).
- **Años:** de 2006 a septiembre de 2026, sin los años de Niño (2017, 2023) ni los de la pandemia (2020, 2021), que tampoco son un año normal; quedan 16 años (13 en las series de La Libertad). 1998 queda fuera del rango.
- **Corrección al paso 2:** los años excluidos se quitan **antes** del promedio móvil. Si no, el Niño de 2017 baja el promedio de fines de 2016 y comienzos de 2018 e infla sus factores. Con la corrección, los factores cambian hasta 0.09 (pesca) y 0.03 (calzado).
- **Para el motor (Matías):**
  - La temporada nacional de producción es **más suave que la de la fixture**. Calzado va de 0.92 a 1.10, frente a 0.7 a 1.5 en la fixture. Mide lo que produce la industria del país, no lo que vende un zapatero de El Porvenir, así que los meses fuertes y flojos que cuenta el cliente siguen pesando más.
  - `fishing` sigue las temporadas de anchoveta (pesca industrial), no la artesanal.
  - `tourism` son pernoctaciones de toda La Libertad (incluye viajes de negocios): casi plana. Para turismo de playa haría falta otra fuente.
  - La columna `std` (dispersión de cada mes entre años) sirve para calibrar la variabilidad del §2.8.

**Extra para el agro:** los meses entre siembra y cosecha del calendario MIDAGRI sirven como sugerencia de `no_income_months` para el formulario y el agente.

### 2.2 `base_probabilities`: probabilidad base de cada escenario
**Fuente:** **ICEN** (Índice Costero El Niño, IGP), serie mensual desde 1950. La propuesta dice "ubicar el archivo vigente" ⚠️.

**Cálculo:**
1. Para cada verano (diciembre a abril), tomar el valor máximo del ICEN.
2. Clasificarlo con las categorías del ENFEN ⚠️ (comprobar los umbrales en la nota técnica del ENFEN): neutra, cálida débil o moderada, fuerte, extraordinaria.
3. Asignarlo a nuestro escenario: neutra → `normal`, débil o moderada → `heavy_rains`, fuerte → `strong_nino`, extraordinaria → `extreme_nino`.
4. `base_probabilities` = frecuencia histórica de cada escenario.

**Salida:** `base_probabilities.parquet` (`scenario`, `probability`, `n_years`, `periodo`).

**Resultado (03/12/2026, `scripts/icen.py`):**
- **Fuente:** el IGP publica el ICEN oficial con la definición ENFEN 2024 (`http://met.igp.gob.pe/datos/ICEN.txt`, de 1950 a septiembre de 2026) y la **lista oficial de eventos El Niño costero con su magnitud** (`http://met.igp.gob.pe/datos/lista_eventos_ICEN.html`).
- **Umbrales:** la nota técnica ENFEN 2024 no se puede descargar (403). Los de la nota de 2012 (débil desde 0.4, moderada desde 1.0, fuerte desde 1.7, extraordinaria desde 3.0, sostenida 3 meses) reproducen 23 de las 26 magnitudes oficiales; difieren 1965, 1993 y 2017. Por eso **manda la lista oficial**:
  1. Un verano (diciembre a abril) es `normal` si no hay un Niño costero oficial activo en esos meses.
  2. Si lo hay, su magnitud es la del ICEN máximo de ese verano, pero nunca mayor que la oficial del evento. Así, 1997 y 2015 (eventos que empiezan en abril) no cuentan como el evento entero.
- **76 veranos (1951 a 2026):**

  | Escenario | Probabilidad | Veranos |
  | --- | --- | --- |
  | `normal` | 0.605 | 46 |
  | `heavy_rains` | 0.316 | 24 |
  | `strong_nino` | 0.053 | 4: 1957, 1973, 2016, 2023 |
  | `extreme_nino` | 0.026 | 2: 1983, 1998 |

- **Años análogos (§2.6), según el índice:** 1998 → `extreme_nino`; 2023 → `strong_nino`; **2017 → `heavy_rains`**, porque el ENFEN lo clasifica como Niño costero moderado aunque en Trujillo fue un desastre. `icen_summers.parquet` trae la clasificación de cada verano.
- **Decisión pendiente (Matías):** con el mapeo de este documento, los Niños débiles cuentan como `heavy_rains`, y eso deja ese escenario en 32 %. Si los débiles (11 veranos) pasan a `normal`, queda `normal` 0.75 y `heavy_rains` 0.17. La fixture usaba 0.60 / 0.25 / 0.10 / 0.05.
- **Hay un Niño costero extraordinario en curso** desde marzo de 2026 (ICEN 4.50 en septiembre). El estado ENFEN de respaldo de la API ahora sale del comunicado vigente (`enfen_bulletins.py`, §2.3).

### 2.3 `enfen_adjustment`: cómo cambian las probabilidades según el estado
**Fuente:** **comunicados oficiales del ENFEN** ✅ `https://www.gob.pe/institucion/senamhi/colecciones/1308-comunicados-enfen` (PDF; leer con `pdfplumber`).

**Cálculo:** hay que comprobar si los comunicados traen una **tabla de probabilidades por magnitud** del Niño costero para el verano. Si la traen:
- `enfen_adjustment[status][scenario] = enfen_prob[scenario] / base_probabilities[scenario]`. Así no cambia el contrato y usamos la probabilidad oficial.
- Guardar el estado vigente (`inactive`, `watch`, `alert`), la fecha y el número de comunicado en Supabase, con copia en `data/fallback/`.

Si no traen esa tabla: multiplicadores fijos por estado, documentados como supuesto.

**Salida:** `enfen_adjustment.parquet` + tabla `enfen_status` en Supabase.

**Resultado (03/12/2026, `scripts/enfen_bulletins.py`):**
- **Fuente:** colección "Comunicados ENFEN" de gob.pe (SENAMHI): 108 PDF, de abril de 2020 a noviembre de 2026. 34 traen la tabla de probabilidades de la magnitud de El Niño costero (región Niño 1+2) para el verano diciembre–marzo; los de 2026 desde el N.° 17 solo la muestran en una figura.
- **Vigente:** Comunicado Oficial ENFEN N.° 21-2026 (30/11/2026), "Alerta de El Niño Costero" → `alert`, magnitud `extraordinary`. Última tabla (N.° 16-2026): débil 0 %, moderado 7 %, fuerte 45 %, extraordinario 48 %. Copia en `data/fallback/enfen_status.json`, que la API usa como estado de respaldo.
- **Estados:** No activo → `inactive`; Vigilancia / Alerta de El Niño costero → `watch` / `alert`. **Una vigilancia o alerta de La Niña costera es `inactive`**: para el Niño no hay aviso, y La Niña no trae las lluvias del norte que modela el motor.
- **Multiplicadores** = prob_ENFEN / prob_base (ICEN), con La Niña y neutro → `normal`, débil y moderado → `heavy_rains`, fuerte → `strong_nino`, extraordinario → `extreme_nino`. Se promedian las tablas por verano y luego los veranos. Las tablas vienen en enteros: el multiplicador mínimo es 0.1.

  | status | normal | heavy_rains | strong_nino | extreme_nino |
  | --- | --- | --- | --- | --- |
  | inactive (veranos 2022, 2023, 2025) | 1.419 | 0.448 | 0.100 | 0.100 |
  | watch (**supuesto**: promedio de inactive y alert) | 0.750 | 0.885 | 3.053 | 4.010 |
  | alert (veranos 2024, 2027) | 0.100 | 1.323 | 6.106 | 8.020 |
- **Para el motor (Matías):** con alerta, el escenario extremo queda en 21 %, frente al 48 % de la tabla vigente, porque el ajuste depende solo del estado. Usar la tabla vigente pediría un cambio de `contract.py`.

### 2.4 `zone_exposure`: peligro de inundación o huaico por distrito (0 a 1)
**Fuentes:**
- **CENEPRED / SIGRID** ✅ `https://sigrid.cenepred.gob.pe/`: capas de susceptibilidad a inundación y a movimientos en masa (huaicos).
- **INGEMMET**, estudio de la quebrada San Ildefonso ✅ `https://app.ingemmet.gob.pe/biblioteca/pdf/Repo-1937-31.pdf`: zonas afectadas en 2017, para validar.
- **Overture Maps** (versión 2026-11-18.0, todo Perú, descargada el 03/12/2026): ubicación de negocios. En esta versión el rubro está en `taxonomy.primary` y `basic_category`, y casi ningún negocio trae región: el distrito sale de cruzar las coordenadas con los límites distritales.

**Cálculo:** por distrito, la proporción de **negocios** (Overture) en zonas de susceptibilidad alta o muy alta. Si no se cruzan puntos, usar la proporción de área. Si hay dos capas, tomar el máximo. Validación: El Porvenir, Florencia de Mora, Trujillo y Víctor Larco (afectados en 2017) deben salir altos.

**Salida:** `zone_exposure.parquet` (`zone`, `exposure`, `method`) + GeoJSON para `GET /exposure`.

**Resultado (03/12/2026, `scripts/cenepred.py`):**
- **Fuente:** CENEPRED, SIGRID, *Estudio de escenarios de riesgo por inundaciones y movimientos en masa ante lluvias intensas asociadas al Fenómeno El Niño* (26/06/2026, actualizado con el Informe Técnico N.° 69-2026/SENAMHI-DMA-SPC; documento 22169). Considera lluvias como las de 1983, 1998, 2017 y 2023. Se descarga sin registro desde la página de escenarios de SIGRID (`sigridv3/storage/escenario_climatico_llu/13_shape.zip`, ≈ 350 MB). Trae los polígonos de susceptibilidad a inundación (`susc_inun`) y a movimientos en masa (`susc_mm`), con nivel 1 (muy bajo) a 5 (muy alto), y una tabla por distrito con las viviendas en áreas de mayor susceptibilidad. Los servicios ArcGIS de SIGRID no listan capas sin sesión; no se usaron.
- **Método:** cada negocio de Overture (25 877 en La Libertad) toma el peor de sus dos niveles; el puntaje es `(nivel − 1) / 4` (alto 0.75, muy alto 1). La exposición de la zona es el promedio de los negocios, encogido hacia una referencia por viviendas con 20 negocios ficticios: `(suma + 20 × referencia) / (negocios + 20)`. Referencia: viviendas en áreas de mayor susceptibilidad = 0.75, el resto = 0.25 (bajo). El área del distrito no pesa en ningún caso. `exposure_method`: `cenepred_businesses` (41 zonas con 20 negocios o más) o `cenepred_households` (43 zonas, sobre todo de la sierra).
- **Solo se cruzan los polígonos de nivel 3 a 5:** el fondo de nivel 2 de inundación es un solo polígono de 1.3 millones de vértices. Un negocio fuera de esos polígonos cuenta como bajo (2), el piso de la capa de inundación en La Libertad.
- **Resultado:** 39 zonas altas (≥ 0.6), 36 medias (0.3 a 0.6) y 9 bajas. La validación de 2017 se cumple: Trujillo 1.00, Víctor Larco Herrera 1.00, El Porvenir 0.99 y Florencia de Mora 0.99 (casi todos sus negocios están en zonas de susceptibilidad muy alta), La Esperanza 0.87, Alto Trujillo 0.90 y Huanchaco 0.81. Las más bajas son distritos altoandinos (Huaso, Mollebamba, Ongón: 0.25).
- **Límites:** es un escenario de lluvias de un Niño, así que casi toda la costa sale alta, como en el estudio de CENEPRED; las diferencias entre zonas costeras son chicas. Overture no tiene todos los negocios (faltan informales y rurales) e incluye algunos lugares que no son negocios. Los valores de alto (0.75) y bajo (0.25) son supuestos de la escala.
- **Base de datos:** `scripts/load_catalogs.py` escribe `zones.exposure` y `zones.exposure_method` con `update_zone_exposure` (`app/db/catalogs.py`). Copia chica en `data/fallback/zone_exposure.parquet`.
- **Pendiente:** el GeoJSON para `GET /exposure`.

### 2.5 `zone_monthly_risk`: probabilidad de impacto por zona y mes
**Fuente:** **SENAMHI PISCO**, lluvia mensual en grilla desde 1981, en NetCDF. Se suele descargar del IRI Data Library ⚠️ (`iridl.ldeo.columbia.edu`, colección SENAMHI PISCO).

**Cálculo:**
1. Lluvia promedio por mes en la grilla de cada distrito → forma de la temporada de lluvias (0 a 1).
2. `zone_monthly_risk = zone_exposure × rain_profile`, como dice tu bloque 2.

**Si no llega:** noviembre a abril con la forma fija de la fixture × exposición.

**Salida:** `zone_monthly_risk.parquet` (`zone`, `month`, `risk`).

**Resultado (03/12/2026, `scripts/zone_monthly_risk.py`):**
- **PISCO no se usó:** el IRI Data Library ahora pide iniciar sesión. En su lugar, **NASA POWER** (API pública, sin clave): climatología mensual de `PRECTOTCORR` (lluvia corregida, mm/día) de 2001 a 2025, grilla MERRA-2 de 0.5° × 0.625°, una sola consulta regional para La Libertad.
- **Método:** cada distrito toma la celda más cercana a su punto; forma de la temporada = lluvia del mes ÷ la del mes más lluvioso; `risk = exposure × rain_profile`. **No se multiplica por la probabilidad del escenario:** el motor ya la aplica (pondera P(atraso) por escenario y, en planificación, escala el riesgo con el estado ENFEN). Multiplicarla aquí la contaría dos veces y dejaría todas las zonas bajo `ZONE_ALERT_THRESHOLD` (0.30).
- **Resultado:** el pico es marzo en casi todas las celdas. En Trujillo la forma es ene 0.66, feb 0.68, mar 1.00, abr 0.65, may 0.27, jun a sep ≤ 0.16, oct 0.47, nov 0.54, dic 0.53. 75 zonas tienen al menos un mes con riesgo ≥ 0.30 y 39 llegan a 0.60.
- **Límites:** MERRA-2 es gruesa y en la costa mezcla la lluvia de la sierra vecina. Para los huaicos tiene sentido (las quebradas bajan de la sierra), pero octubre sale con riesgo ≥ 0.30 en 41 zonas costeras, un mes antes de la temporada de noviembre a abril del supuesto original.

### 2.6 `shock`: cuánto cae el ingreso de cada giro en cada escenario
**Fuente:** **series mensuales del BCRP por sector en La Libertad** (las mismas de 2.1), en los **años análogos**.

**Cálculo:**
1. Clasificar 1998, 2017 y 2023 en nuestros escenarios con el ICEN (2.2). No asumir la categoría: usar la del índice.
2. Para cada sector: `caída = 1 − (valor real de enero a abril del año análogo) / (valor esperado sin Niño)`. El valor esperado es el mismo período del año anterior, ajustado por la tendencia.
3. Si un escenario no tiene año análogo, interpolar entre los vecinos y marcarlo como supuesto.

**Respaldo para contar en la demo:** Andina reporta S/ 2,491 millones en deudas mype reprogramadas por el Niño de 2017 ✅.

**Salida:** `shock.parquet` (`scenario`, `sector`, `drop`, `analog_year`).

**Resultado (03/12/2026, `scripts/shock_analogs.py`):**
- Series del BCRP de los 15 sectores; las nacionales desde 1994. Análogos según el ICEN: 1998 → `extreme_nino`, 2017 → `heavy_rains`, 2023 → `strong_nino`.
- **Caída** = 1 − enero–abril real / esperado, con el esperado = enero–abril del año anterior × el crecimiento geométrico anual de los 3 años previos. Una caída negativa (creció más que su tendencia) queda en 0; `raw_drop` guarda el valor sin recortar.
- **Supuestos:** agroexportación (serie hasta 2022) y turismo (hasta 2019) solo tienen 2017; sus escenarios fuerte y extremo se extrapolan con la razón entre escenarios de los sectores que los tienen (fuerte/lluvias 1.90; extremo/fuerte 1.44).
- **Promedio entre sectores:** `heavy_rains` 0.051, `strong_nino` 0.097, `extreme_nino` 0.139 (orden correcto). **En 9 sectores el orden no se cumple uno por uno**: las series nacionales mezclan el Niño con la recesión y las protestas de 2023 y con la crisis asiática de 1998. Calzado, por ejemplo, queda en 0 / 0 / 0.075. Pesca solo cae en 1998 (0.67). Pendiente con Matías: forzar el orden (máximo acumulado) o usar series regionales.

### 2.7 `supplier_business_type`: contagio por proveedores (bloque 3)
**Fuente:** padrón SUNAT (rubros por distrito) + una **tabla manual corta** (por ejemplo, calzado ← curtiembre y cuero). Solo para los giros de la demo.

### 2.9 Catálogo de giros y zonas (padrón SUNAT)
**Resultado (03/12/2026, `scripts/districts.py` y `scripts/sunat_registry.py`):**
- **Zonas = los 84 distritos de La Libertad.** Límites de HDX COD-AB (IGN, 83 distritos, vigentes desde 2020) más **Alto Trujillo (130112)**, creado después: su polígono sale de OpenStreetMap (relación 21119880) y se resta de El Porvenir y Huanchaco. Los 84 UBIGEO coinciden con los del padrón. `districts.parquet` es GeoParquet (WKB, EPSG:4326) y sirve para cruzar con CENEPRED y Overture.
- **Solo RUC 20 activos.** El padrón trae dirección solo para las personas jurídicas: de 12 millones de RUC 10 activos, solo 148 de La Libertad tienen UBIGEO. Se excluyen 1470 RUC 20 que no son negocios (Estado, iglesias, sindicatos, clubes, asociaciones sin giro). Quedan **43 107 empresas activas**.
- **27 giros por palabras del nombre**, cada uno con su sector BCRP (§2.1). El 50 % queda en `other_business` ("Inversiones…", "Corporación…", "Servicios generales…", que no dicen el rubro). Minería usa la temporada de `manufacturing` porque no hay serie de minería; `CONSORCIO` se cuenta como construcción (casi siempre es obra pública).
- **Validación (apartado 3 de la propuesta):** cuero y calzado son el 3.5 % de las empresas de El Porvenir, 1.1 % en Florencia de Mora, 0.7 % en La Esperanza y 0.1 % en el Cercado: unas 27 veces más concentrado (la propuesta, con el padrón del 24/11, decía 26).
- **Privacidad:** las salidas son solo conteos por distrito y giro; nunca guardan RUC ni razón social.
- **Salidas:** `districts.parquet`, `zones.parquet`, `business_types.parquet`, `sunat_companies.parquet` y la copia versionada `data/fallback/{business_types,zones}.json`. `scripts/load_catalogs.py` los carga en Supabase (`zones`, `business_types`, `zone_business_types`).

### 2.8 Variabilidad del ingreso (propuesta nueva)
Hoy `simulation.py` usa constantes inventadas: ±20 % de un mes a otro y ±10 % de un año a otro. Se pueden calibrar así:
- **Variación anual por giro:** desviación estándar del crecimiento interanual de la serie BCRP de su sector.
- **Variación mensual:** **INEI ENAHO** ✅ `https://proyectos.inei.gob.pe/microdatos/` (ingresos de independientes por oficio; falta ver si alcanza la muestra para La Libertad) o el historial de los datos sintéticos de la Caja.

**Esto requiere agregar un campo al `DataContext`** (por ejemplo, `sigma_anual: dict[str, float]`). Lo vemos juntos como cambio de `contract.py`.

---

## 3. Otros riesgos además de las lluvias (después de la final)

No entran en el motor para la final. Los dejamos anotados para contar en la demo que el modelo se puede ampliar:

| Riesgo | Afecta a | Fuente |
| --- | --- | --- |
| Oleaje anómalo | Pesca artesanal, turismo de playa | Avisos de la Dirección de Hidrografía y Navegación (Marina) ⚠️ |
| Precios de venta o de insumos | Agro, calzado (cuero) | MIDAGRI (precios en chacra), INEI (IPC) ⚠️ |
| Bloqueos y conflictos sociales | Comercio, agro, transporte | Defensoría del Pueblo, reporte mensual de conflictos sociales ⚠️ |

---

## 4. Reglas para todos los Parquet

- Cada Parquet lleva las columnas **`source`** y **`downloaded_on`**. Así, si el jurado pregunta, mostramos de dónde sale cada número.
- Todo valor que no salga de una fuente se marca como **`supuesto`** en la columna `source`. Así sabemos qué falta.
- **Cobertura total:** todo giro y toda zona del catálogo tienen valor en cada campo. Si falta alguno, se usa el de su sector o un valor por defecto documentado (ya lo dice el contrato).
- **Privacidad:** de SUNAT solo se guardan agregados por zona y rubro, nunca RUC ni razón social.

## 5. Orden sugerido

1. **Bloque 1:** `seasonality` (BCRP), `base_probabilities` (ICEN) y `enfen_adjustment` (ENFEN). Con eso el motor deja de usar la fixture en lo que se ve en la demo.
2. **Bloque 2:** `zone_exposure` (CENEPRED), `zone_monthly_risk` y `shock` (años análogos). Son lo que necesitan el plan B y la alerta temprana.
3. **Si sobra tiempo:** PISCO, variabilidad calibrada y contagio por proveedores.
