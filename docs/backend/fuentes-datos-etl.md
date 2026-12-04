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
| `zone_monthly_risk` | CHIRPS v3.0 (en vez de SENAMHI PISCO; respaldo: NASA POWER) + exposición | `zone_rainfall.py`, `zone_monthly_risk.py` ✅ | 2 | Noviembre a abril fijo × exposición |
| `shock` | BCRP (años análogos 1998, 2017, 2023) | `shock_analogs.py` ✅ | 2 | Tabla fija documentada como supuesto |
| `supplier_business_type` | Padrón SUNAT + tabla manual | `supplier_links.py` ✅ | 3 | Cada giro es su propio proveedor |
| Catálogo de giros y zonas | Padrón SUNAT (descargado el 03/12/2026) y límites distritales HDX COD-AB + OSM | `districts.py`, `sunat_registry.py` ✅ | 1 | — |
| Variabilidad del ingreso (σ) y temporada bayesiana | BCRP (modelo jerárquico por sector, §2.12); ENAHO / datos de la Caja quedan para calibrar negocios individuales | `bayes_seasonality.py` ✅ (grupo `bayes`) | 3 | Constantes actuales de `simulation.py` y `sector_seasonality` |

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

**Resultado (03/12/2026, `scripts/zone_monthly_risk.py` con NASA POWER; hoy es el respaldo):**
- **PISCO no se usó:** el IRI Data Library ahora pide iniciar sesión. En su lugar, **NASA POWER** (API pública, sin clave): climatología mensual de `PRECTOTCORR` (lluvia corregida, mm/día) de 2001 a 2025, grilla MERRA-2 de 0.5° × 0.625°, una sola consulta regional para La Libertad.
- **Método:** cada distrito toma la celda más cercana a su punto; forma de la temporada = lluvia del mes ÷ la del mes más lluvioso; `risk = exposure × rain_profile`. **No se multiplica por la probabilidad del escenario:** el motor ya la aplica (pondera P(atraso) por escenario y, en planificación, escala el riesgo con el estado ENFEN). Multiplicarla aquí la contaría dos veces y dejaría todas las zonas bajo `ZONE_ALERT_THRESHOLD` (0.30).
- **Resultado:** el pico es marzo en casi todas las celdas. En Trujillo la forma es ene 0.66, feb 0.68, mar 1.00, abr 0.65, may 0.27, jun a sep ≤ 0.16, oct 0.47, nov 0.54, dic 0.53. 75 zonas tienen al menos un mes con riesgo ≥ 0.30 y 39 llegan a 0.60.
- **Límites:** MERRA-2 es gruesa y en la costa mezcla la lluvia de la sierra vecina. Para los huaicos tiene sentido (las quebradas bajan de la sierra), pero octubre sale con riesgo ≥ 0.30 en 41 zonas (casi todas de la costa), un mes antes de la temporada de noviembre a abril del supuesto original.

**Resultado (03/12/2026, `scripts/zone_rainfall.py` con CHIRPS v3.0; es la fuente vigente):**
- **Fuente:** **CHIRPS v3.0** del Climate Hazards Center (UC Santa Barbara): lluvia mensual en mm a 0.05° (≈ 5.5 km) desde 1981, satélite más estaciones. Pública por HTTPS, sin clave ni registro (`data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/netcdf/`). Se eligió porque es 10 veces más fina que MERRA-2, cubre 1998, 2017 y 2023 con la misma serie y no pide cuenta. **PISCO sigue sin usarse:** el IRI Data Library pide iniciar sesión, no se encontró una copia abierta (por ejemplo, en Zenodo) y su versión estable termina en 2016, sin 2017 ni 2023.
- **Descarga:** solo el recuadro de La Libertad (−79.8 a −76.8, −9.1 a −6.8; 46 × 60 píxeles) y los meses de enero de 1991 a abril de 2023 (388), leídos por rangos de bytes del NetCDF mundial (8.3 GB) con netCDF4. Baja ≈ 40 bloques comprimidos en ≈ 2.5 minutos; el recorte queda en `data/raw/chirps_v3_monthly_la_libertad_AAAA-MM-DD.npz` (3 MB).
- **Lluvia por zona:** promedio de los píxeles de tierra cuyo centro cae dentro del distrito (DuckDB spatial). Los 6 distritos sin ningún centro de píxel de tierra adentro (más chicos que un píxel o pegados al mar: Alto Trujillo, Florencia de Mora, Jequetepeque, La Esperanza, Moche y Víctor Larco Herrera) toman el píxel de tierra más cercano a su punto.
- **Climatología** (`zone_rainfall_climatology.parquet`): promedio de 1991 a 2020 por mes. **Años análogos** (`zone_rainfall_analogs.parquet`): lluvia de enero a abril de 1998, 2017 y 2023 y `ratio_to_climatology` = lluvia ÷ climatología del mes, con el escenario del ICEN (1998 `extreme_nino`, 2017 `heavy_rains`, 2023 `strong_nino`). El divisor tiene un piso de 1 mm.
- **CHIRPS en la costa desértica:** de Pacasmayo a Virú da entre 45 y 155 mm al año, repartidos casi parejo entre los 12 meses (Trujillo: de 4 a 8 mm todos los meses, incluido julio), cuando las estaciones de la costa registran apenas unos milímetros al año fuera de los Niños. Es un piso de ruido del producto, no lluvia. Por eso:
  - **Forma de la temporada:** las 29 zonas con menos de 200 mm al año toman la forma del distrito no árido más cercano (`profile_zone`): Trujillo, Víctor Larco Herrera, Moche, Salaverry y Laredo, la de Poroto; El Porvenir, Alto Trujillo, Florencia de Mora, La Esperanza, Huanchaco y el valle de Chicama, la de Simbal; Ascope y Casa Grande, la de Sinsicap; Pacasmayo y Chepén, la de Cascas; Virú la de Carabamba; Chao y Guadalupito la de Santiago de Chuco. Es la lluvia de la sierra baja que baja por las quebradas y causa los huaicos. La forma con su propia lluvia saldría plana (mayo igual que marzo).
  - **Anomalías de la costa:** el piso de ruido infla la climatología, así que los cocientes de la costa salen **por debajo** de lo que llovió de verdad. Sirven para comparar años y zonas, no como medida absoluta.

**Cómo cambió la forma de la temporada** (`zone_monthly_risk.py` usa CHIRPS si existe `zone_rainfall_climatology.parquet`; si no, NASA POWER como antes):

| Zona | Fuente | Ene | Feb | Mar | Abr | May | Jun | Jul | Ago | Sep | Oct | Nov | Dic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Trujillo | NASA POWER | 0.66 | 0.68 | 1.00 | 0.65 | 0.27 | 0.06 | 0.16 | 0.04 | 0.15 | **0.47** | 0.54 | 0.53 |
| Trujillo | CHIRPS (forma de Poroto) | 0.51 | 0.74 | 1.00 | 0.47 | 0.12 | 0.10 | 0.04 | 0.12 | 0.11 | **0.23** | 0.26 | 0.27 |
| Huamachuco | NASA POWER | 0.71 | 0.72 | 1.00 | 0.72 | 0.34 | 0.10 | 0.17 | 0.08 | 0.18 | 0.53 | 0.63 | 0.60 |
| Huamachuco | CHIRPS (propia) | 0.64 | 0.83 | 1.00 | 0.64 | 0.24 | 0.06 | 0.03 | 0.05 | 0.23 | 0.57 | 0.50 | 0.70 |

- **Octubre deja de salir alto en la costa:** las zonas con riesgo ≥ 0.30 en octubre bajan de 41 a 3, y las 3 son de la sierra oriental (Huamachuco, Pataz y Sartimbamba), donde octubre sí es el inicio de las lluvias (Huamachuco: 112 mm en octubre frente a 198 en marzo). En la costa la temporada se concentra de enero a abril; noviembre y diciembre también bajan (Trujillo 0.26 y 0.27).
- Los meses-zona con riesgo ≥ 0.30 bajan de 387 a 226. Siguen 75 zonas con algún mes ≥ 0.30 y 39 con alguno ≥ 0.60, porque el pico de la forma sigue siendo 1 y el máximo del riesgo es la exposición.

**Cuánto más llovió en los años análogos** (cociente sobre la climatología 1991-2020; "ene-abr" = lluvia de enero a abril ÷ climatología de enero a abril):

| Zona | Año (escenario) | Ene | Feb | Mar | Abr | Ene-abr | mm ene-abr / normal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| El Porvenir | 1998 (`extreme_nino`) | 2.2 | 3.2 | 2.0 | 0.1 | 2.1 | 70 / 33 |
| El Porvenir | 2017 (`heavy_rains`) | 1.6 | 0.7 | 2.3 | 0.0 | 1.4 | 45 / 33 |
| El Porvenir | 2023 (`strong_nino`) | 3.8 | 1.0 | 1.5 | 1.1 | 1.8 | 60 / 33 |
| Trujillo | 1998 | 3.2 | 2.8 | 2.0 | 0.0 | 2.2 | 60 / 27 |
| Trujillo | 2017 | 1.7 | 0.6 | 1.9 | 0.2 | 1.2 | 32 / 27 |
| Trujillo | 2023 | 4.0 | 1.2 | 1.7 | 1.0 | 2.1 | 56 / 27 |
| Huanchaco | 1998 | 1.1 | 3.4 | 2.5 | 0.5 | 2.3 | 79 / 35 |
| Huanchaco | 2017 | 1.8 | 0.3 | 2.7 | 0.0 | 1.5 | 52 / 35 |
| Huanchaco | 2023 | 4.3 | 0.9 | 1.5 | 1.2 | 1.8 | 62 / 35 |
| Chocope | 1998 | 0.6 | 4.6 | 2.9 | 0.7 | 2.7 | 63 / 24 |
| Chocope | 2017 | 2.6 | 0.3 | 4.8 | 0.0 | 2.3 | 55 / 24 |
| Chocope | 2023 | 4.6 | 1.1 | 3.2 | 1.6 | 2.6 | 62 / 24 |
| Huamachuco (sierra) | 1998 | 1.5 | 1.5 | 1.5 | 1.5 | 1.5 | 926 / 615 |
| Huamachuco (sierra) | 2017 | 1.4 | 0.6 | 1.3 | 0.9 | 1.1 | 652 / 615 |
| Huamachuco (sierra) | 2023 | 2.3 | 0.9 | 1.0 | 1.1 | 1.3 | 770 / 615 |

- En la costa, 1998 y 2023 duplican la lluvia de enero a abril; 2017 la duplica en Chocope y el valle de Chicama, pero en Trujillo, El Porvenir y Huanchaco solo llega a 1.2-1.5. **CHIRPS no ve bien 2017 en Trujillo**, aunque fue el año de los huaicos de El Porvenir: esos huaicos bajaron de las quebradas, y es probable que el satélite capte mal la lluvia de las nubes bajas y cálidas de la costa. En 2017 febrero sale seco (0.3 a 0.7) en las cinco zonas.
- En la sierra el Niño no siempre llueve más: Huamachuco sube 1.5 en 1998, pero 2017 y 2023 quedan cerca de lo normal. En promedio, las 55 zonas no áridas tienen 1.6 en 1998, 1.1 en 2017 y 1.4 en 2023 (de enero a abril); las 29 de la costa árida, 3.5, 1.9 y 2.0.

**Propuesta para el disparador del plan B** (solo documento; el motor y `plan_b.py` no cambian):
- **Lo que no cambia:** el disparador (alerta del ENFEN o emergencia en la zona) habilita el plan B en las zonas y meses con riesgo ≥ `ZONE_ALERT_THRESHOLD`, y se aplica solo si el cliente acepta.
- **Lo nuevo: "impacto confirmado por lluvia" en la zona.** Con el disparador activo, una zona queda confirmada si su lluvia **acumulada desde enero** supera **2 veces su climatología** del mismo período (costa árida, las 29 zonas con `profile_zone` distinto) o **1.75 veces** (el resto), medida al cierre de febrero, marzo o abril. Se acumula desde enero porque un solo mes es muy ruidoso; se empieza en febrero porque enero solo da falsas alarmas.
- **Qué hace la confirmación:** el asesor contacta primero a los clientes de las zonas confirmadas y la planificación las marca. **No es requisito:** una zona sin confirmación conserva el plan B habilitado por el ENFEN (2017 en Trujillo no se habría confirmado). Tampoco reemplaza la aceptación del cliente.
- **Calibración con los datos** (veranos normales del ICEN entre 1991 y 2020: 18; una zona "salta" si alguno de febrero, marzo o abril supera el umbral):

  | Zonas | Umbral | Saltan en veranos normales | 1998 | 2017 | 2023 |
  | --- | --- | --- | --- | --- | --- |
  | Costa árida (29) | 2.0 | 12.6 % | 24 | 15 | 20 |
  | No árida (55) | 1.75 | 6.6 % | 23 | 0 | 17 |

  Además salta 1993 (lluvias fuertes según el ICEN: 23 zonas de la costa y 15 de las otras). En los demás veranos de lluvias fuertes o Niño de 1991 a 2020 (1992, 1995, 1997, 2002, 2007, 2012, 2015, 2016 y 2019) no salta ninguna zona. Con el ENFEN en alerta como condición previa, las falsas alarmas de los veranos normales casi no cuentan, porque en esos veranos no hay alerta. Si se quiere menos ruido, medir desde marzo: la costa baja a 2.7 % de falsas alarmas, pero confirma 14 zonas en 2023 en vez de 20.
- **Primeras confirmaciones:** en 1998, 22 de las 24 zonas costeras confirmadas ya lo estaban al cierre de febrero; en 2017, las 15 al cierre de marzo; en 2023, 19 de 20 al cierre de febrero.

**Implementado (04/12/2026): lluvia de la temporada en curso (`scripts/zone_rainfall_current.py`)**
- **Qué publica el CHC** (verificado en `data.chc.ucsb.edu` el 04/12/2026): el **final mensual** en NetCDF por año (`monthly/global/netcdf/by_year/chirps-v3.0.AAAA.monthly.nc`, mismo producto que la climatología; hoy llega a **octubre de 2026**, se actualiza hacia la tercera semana del mes siguiente) y el **preliminar mensual** en GeoTIFF global (`prelim/monthly/global/tifs/chirps-v3.0.AAAA.MM.tif`, 7200 × 2400 píxeles de 0.05°, `-9999` sin dato, 22 MB; sale el día 2 del mes siguiente, hoy llega a **noviembre de 2026**). También hay péntadas (`prelim/pentads/`, 6 por mes, 2 días después de cada una, GeoTIFF de 3.5 MB solo para Latinoamérica) y décadas. **Se usan los meses completos**: final si ya salió y preliminar si no. Las péntadas no, porque un mes a medias no se compara con la climatología del mes completo (sería una mejora: acumulado parcial frente a la climatología prorrateada). El preliminar no pasa el mismo control de calidad que el final y puede cambiar un poco cuando sale el final.
- **Lectura:** el final, por rangos de bytes del NetCDF de cada año (`zone_rainfall.read_netcdf_crop`, el mismo recuadro de La Libertad); el preliminar, se baja el GeoTIFF entero y se recorta con Pillow (que ya viene con el grupo `etl`). Las dos grillas coinciden (se comprueba). El píxel de cada zona sale de `zone_rainfall.zone_pixels`, sin duplicar código. El recorte queda en `data/raw/chirps_v3_current_la_libertad_AAAA_FECHA.npz`.
- **Temporada:** de noviembre al último mes completo, sin pasar de abril. Hoy (diciembre de 2026) es la de 2026-2027, con **solo noviembre**, del preliminar.
- **Tabla** `zone_rainfall_current.parquet` (84 zonas × meses): `zone`, `season`, `year`, `month`, `rain_mm`, `climatology_mm`, `ratio_to_climatology` (mismo piso de 1 mm), `season_ratio_to_date` (acumulado desde noviembre ÷ climatología acumulada), `cumulative_ratio` (lo mismo desde enero; nulo antes), `arid_coast`, `threshold`, `confirmed`, `product` (`final` o `preliminary`), `source`, `downloaded_on`. Copia en `data/fallback/zone_rainfall_current.json` (`scripts/export_fallback.py`, 47 KB).
- **Umbral** (el de la propuesta, sin cambios): `confirmed` es verdadero en el cierre de febrero, marzo o abril si `cumulative_ratio` ≥ **2.0** (costa árida: las 29 zonas con menos de 200 mm al año en CHIRPS) o ≥ **1.75** (las otras 55). Se comprobó con la calibración de arriba: con los datos de 1998, 2017 y 2023 el ETL confirma 24, 15 y 20 zonas de la costa árida y 23, 0 y 17 de las otras, las mismas cifras de la tabla.
- **Qué muestra la API (solo informativo):** `POST /schedules` trae `plan_b.rain_confirmation` (en el plan B que se ofrece) y, con `confirmed: true`, un aviso en `notices`; `GET /planning/zones` trae `rain_confirmations` por zona; el sustento para el comité (`/schedules/committee-report`) agrega una frase y la fuente. **No cambia ninguna cifra del motor** (cuotas, P(atraso), presión de pago ni la regla de oferta del plan B), y no es requisito: el plan B sigue habilitándose con el ENFEN y se aplica solo si el cliente acepta (reglas 5 y 6). La señal solo vale en su temporada (de noviembre a octubre): una tabla de otra temporada se ignora.
- **Hoy:** ninguna zona supera el umbral, porque con noviembre no se puede confirmar (la medida es desde enero y se cierra en febrero). La lluvia de noviembre, para ver el orden de magnitud, va en 1.13 veces lo normal (mediana de las 84 zonas; Trujillo 0.96, Huamachuco 1.80). Como ensayo con la temporada pasada (`--season-start 2025`, todo del final), 38 de las 84 zonas habrían quedado confirmadas (12 de 29 de la costa árida y 26 de 55 de las otras), entre ellas Trujillo, Víctor Larco Herrera, Moche, Salaverry, Virú y Guadalupito.
- **Límites:** (1) en la costa árida CHIRPS subestima los cocientes (piso de ruido), así que son una **señal relativa**, no una medida absoluta, y 2017 en Trujillo no se confirmaría; (2) el preliminar puede cambiar al salir el final, y la tabla se vuelve a generar cada mes; (3) los umbrales salen de 30 años de veranos en 84 zonas: son una calibración, no una prueba, y en veranos normales saltan 12.6 % (costa árida) y 6.6 % (resto) de las zonas, un ruido que la condición previa del ENFEN en alerta casi anula; (4) una zona confirmada solo prioriza el contacto del asesor: no sustituye al ENFEN ni a la aceptación del cliente; (5) antes de febrero no hay confirmación posible.
- **Cada cuánto:** una vez al mes, a partir del día 3 (cuando sale el preliminar), y copiar el respaldo (`backend/scripts/README.md`).

### 2.6 `shock`: cuánto cae el ingreso de cada giro en cada escenario
**Fuente:** **series mensuales del BCRP por sector en La Libertad** (las mismas de 2.1), en los **años análogos**.

**Cálculo:**
1. Clasificar 1998, 2017 y 2023 en nuestros escenarios con el ICEN (2.2). No asumir la categoría: usar la del índice.
2. Para cada sector: `caída = 1 − (valor real de enero a abril del año análogo) / (valor esperado sin Niño)`. El valor esperado es el mismo período del año anterior, ajustado por la tendencia.
3. Si un escenario no tiene año análogo, interpolar entre los vecinos y marcarlo como supuesto.
4. Forzar el orden por sector: máximo acumulado en `normal ≤ heavy_rains ≤ strong_nino ≤ extreme_nino` (detalle y tabla en el resultado).

**Respaldo para contar en la demo:** Andina reporta S/ 2,491 millones en deudas mype reprogramadas por el Niño de 2017 ✅.

**Salida:** `shock.parquet` (`scenario`, `sector`, `drop`, `raw_drop`, `analog_years`, `n_analogs`, `series_id`, `geography`, `source`, `downloaded_on`).

**Resultado (03/12/2026, `scripts/shock_analogs.py`):**
- Series del BCRP de los 15 sectores; las nacionales desde 1994. Análogos según el ICEN: 1998 → `extreme_nino`, 2017 → `heavy_rains`, 2023 → `strong_nino`.
- **Caída** = 1 − enero–abril real / esperado, con el esperado = enero–abril del año anterior × el crecimiento geométrico anual de los 3 años previos. Una caída negativa (creció más que su tendencia) queda en 0; `raw_drop` guarda el valor sin recortar.
- **Supuestos:** agroexportación (serie hasta 2022) y turismo (hasta 2019) solo tienen 2017; sus escenarios fuerte y extremo se extrapolan con la razón entre escenarios de los sectores que los tienen (fuerte/lluvias 1.90; extremo/fuerte 1.44).
- **Orden monótono (máximo acumulado):** las series nacionales mezclan el Niño con la recesión y las protestas de 2023 y con la crisis asiática de 1998, y en 9 de 15 sectores la caída, ya recortada a 0, no crecía de un escenario al siguiente (imprenta: 0.185 / 0 / 0; metalmecánica: 0.007 / 0.196 / 0.015). La regla: por sector, `normal ≤ heavy_rains ≤ strong_nino ≤ extreme_nino`, y cada escenario toma el máximo entre su caída y la de los más suaves. `scripts/shock_analogs.py` la aplica al armar la tabla (`enforce_monotone`): `raw_drop` conserva el promedio de los análogos tal como salió (sin recortar ni subir) y `drop` es el valor final; en las filas que sube, `source` lo dice. `app/datasets/context.py` la repite al cargar como red de seguridad: una tabla vieja o editada a mano no puede romper el orden, y si sube algo lo registra en el log y lo avisa en `notices`. La copia `data/fallback/shock.json` se corrigió con `python -m scripts.shock_analogs --fix-fallback`, sin volver a descargar. Es un supuesto de diseño (un escenario más severo no golpea menos), no una medición: en los sectores corregidos el golpe de los escenarios altos es el del más suave, o el de un análogo contaminado.

  | Sector | Escenario | Crudo (`raw_drop`) | Corregido (`drop`) |
  | --- | --- | ---: | ---: |
  | `agriculture` | `extreme_nino` | 0.058 | 0.069 |
  | `manufacturing` | `extreme_nino` | 0.004 | 0.098 |
  | `apparel` | `extreme_nino` | 0.097 | 0.137 |
  | `bakery` | `extreme_nino` | −0.179 | 0.148 |
  | `printing` | `strong_nino` | −0.125 | 0.185 |
  | `printing` | `extreme_nino` | −0.418 | 0.185 |
  | `metalworking` | `extreme_nino` | 0.015 | 0.196 |
  | `construction` | `extreme_nino` | 0.072 | 0.155 |
  | `retail` | `strong_nino` | −0.028 | 0.037 |
  | `services` | `strong_nino` | 0.006 | 0.027 |

  Los demás sectores no cambian (calzado queda en 0 / 0 / 0.075 y pesca en 0 / 0 / 0.665: planos al principio porque sus series solo caen en el análogo más severo). Donde se sube, el escenario fuerte o extremo queda igual al anterior: no se inventa una severidad que la serie no mide. Alternativa que sigue abierta: series regionales de La Libertad para los 9 sectores.
- **Promedio entre sectores:** `heavy_rains` 0.051, `strong_nino` 0.113, `extreme_nino` 0.189 (antes de la corrección, 0.051 / 0.097 / 0.139).

### 2.7 `supplier_business_type`: contagio por proveedores (bloque 3)
**Fuente:** padrón SUNAT (rubros por distrito) + una **tabla manual corta** (por ejemplo, calzado ← curtiembre y cuero). Solo para los giros de la demo.

**Resultado (03/12/2026, `data/fallback/supplier_business_types.json` y `scripts/supplier_links.py`):**
- **Tabla manual versionada**, una fila por cada uno de los 27 giros (`business_type`, `supplier_business_type`, `rationale`, `source`). **9 giros tienen un proveedor** distinto; los otros 18 son su propio proveedor, porque su insumo viene de fuera de la región o ya está en el mismo giro. Si no hay fuente, `source` dice `supuesto`.
- **`context.py`** la lee con `read_table` y la usa para los giros del catálogo; las filas con un giro que no existe, o repetidas, se descartan y se avisan en `notices`. Sin tabla, cada giro es su propio proveedor (se avisa como supuesto).
- **Exposición del proveedor** (`data/processed/supplier_exposure.parquet`) = media de la exposición de las zonas donde están las empresas del giro proveedor, ponderada por empresas activas (`sunat_companies` × `zone_exposure`).
- **Co-ubicación** (evidencia, columna `colocation_index`) = Σ_z p_giro(z) · LQ_proveedor(z): mayor que 1 si el giro está donde se concentran sus proveedores. Calzado ← cuero da **3.47**: los talleres están en los distritos donde hay 3.5 veces más curtiembres que en el promedio de la región (El Porvenir y La Esperanza).

| Giro | ← Proveedor | Por qué | Fuente | Exp. proveedor (empresas) | Co-ubicación |
| --- | --- | --- | --- | --- | --- |
| Calzado (`footwear`) | Cuero e insumos (`leather`) | Cuero, suelas y hormas de las curtiembres de El Porvenir y La Esperanza | Benites Gutiérrez et al. (2023), clúster cuero y calzado de Trujillo; padrón SUNAT | 0.926 (35) | 3.47 |
| Cuero (`leather`) | Pecuario (`livestock`) | Cueros de vacuno y caprino de camales y crianza | supuesto | 0.931 (260) | 0.89 |
| Panadería (`bakery`) | Molinos y alimentos (`food_processing`) | La harina viene de los molinos; el trigo es casi todo importado | Midagri (DGESEP): la producción nacional cubre ≈ 9 % del trigo | 0.892 (184) | 0.96 |
| Molinos y alimentos (`food_processing`) | Agrícola (`agriculture`) | Piladoras de arroz e ingenios dependen de la cosecha del valle | supuesto | 0.862 (1003) | 1.92 |
| Agroexportadora (`agroexport`) | Agrícola (`agriculture`) | Empacan palta, espárrago y arándano de fundos y productores | supuesto | 0.862 (1003) | 1.92 |
| Pecuario (`livestock`) | Molinos y alimentos (`food_processing`) | El alimento balanceado es el principal insumo de la crianza | supuesto | 0.892 (184) | 1.48 |
| Ferretería (`hardware_store`) | Construcción (`construction`) | Dependencia de demanda: vende sobre todo a obras | supuesto | 0.919 (5992) | 0.99 |
| Restaurante (`restaurant`) | Agrícola (`agriculture`) | Verduras, arroz y limón; en 2017 se dispararon por cultivos perdidos y vías cortadas | INEI, Informe Técnico N.° 04 (precios, marzo 2017): alimentos +2.85 % por el Niño costero | 0.862 (1003) | 0.93 |
| Bodega (`grocery`) | Comercio en general (`general_trade`) | Se abastecen de distribuidoras y mayoristas | supuesto | 0.937 (2446) | 1.02 |
| Los otros 18 giros (confecciones, muebles, imprenta, metalmecánica, agrícola, pesca, minería, construcción, transporte, turismo, salud, educación, automotriz, servicios, comercio, otras industrias, otros) | El mismo giro | Insumo de fuera de la región o dentro del mismo giro | supuesto | Confecciones: 0.967 (119) | — |

**Límites:**
- El padrón ubica cada empresa por su **domicilio fiscal**: el agro aparece en Trujillo aunque los fundos estén en los valles. Por eso la exposición del proveedor discrimina poco (0.86 a 0.98): casi todos los proveedores están en el área metropolitana, que tiene exposición cercana a 1.
- Una sola relación por giro. La pesca también abastece a los restaurantes (cevicherías); se eligió el agro por la evidencia de 2017.
- Cuero y calzado comparten el sector BCRP `footwear`, y su golpe nacional es 0 en `heavy_rains` y `strong_nino` (§2.6). El contagio no puede crear un golpe que la serie no tiene (ver la propuesta).

**Propuesta para Matías. Implementada el 04/12/2026: la opción 1, en `cash_flow.drop_by_scenario`, con `SUPPLIER_CONTAGION = 0.5` (supuesto sin fuente); la opción 2 sigue sin hacerse.** Hoy `cash_flow.drop_by_scenario` calcula `golpe[escenario][giro] × exposición(zona) × perfil de lluvia`. Dos opciones, de menor a mayor cambio:

1. **Golpe del proveedor, sin cambiar el contrato.** El golpe de un giro en un escenario es el máximo entre el suyo y el de su proveedor por un factor de contagio λ:
   ```python
   supplier = ctx.supplier_business_type.get(req.business_type, req.business_type)
   shocks = np.array([
       max(ctx.shock[sc][req.business_type], p.supplier_contagion * ctx.shock[sc][supplier])
       for sc in SCENARIOS
   ])
   ```
   `ctx.shock` ya está indexado por giro, así que basta con `supplier_business_type`. λ (`supplier_contagion`) iría a `Parameters` como supuesto (0.5). Con λ = 0.5, en `strong_nino`: ferretería pasa de 0 a 0.078 (construcción 0.155); restaurante, de 0.006 a 0.035 (agro 0.069); pecuario, de 0.012 a 0.049. **Calzado, panadería y confecciones no cambian**: calzado comparte sector con el cuero, la panadería ya cae más que los molinos y confecciones es su propio proveedor. Si el giro es su propio proveedor, la fórmula deja el golpe igual.
2. **Exposición del proveedor (el caso del zapatero), con cambio de contrato.** Se agrega `supplier_exposure: dict[str, float]` al `DataContext` (giro proveedor → exposición, de `supplier_exposure.parquet`) y, solo si el proveedor es otro giro, la exposición efectiva combina la de la zona y la del proveedor como dos golpes independientes:
   `e_efectiva = 1 − (1 − e_zona) × (1 − λ × e_proveedor)`.
   Nunca baja la exposición, no pasa de 1 y no cuenta dos veces cuando el giro es su propio proveedor. Ejemplo: un zapatero en una zona con exposición 0.5 y λ = 0.5 queda en 1 − 0.5 × (1 − 0.5 × 0.926) = 0.73. En el área metropolitana de Trujillo (exposición de 0.81 a 1) cambia poco, porque el cliente ya comparte el peligro de su proveedor. Requiere avisar el cambio de `contract.py`, agregar `supplier_exposure` a `scripts/export_fallback.py` y leerlo en `context.py`.

Recomendación: **la opción 1 ya**, porque no toca el contrato y usa datos que ya están. La opción 2 solo vale la pena si además se resuelve el golpe local del calzado (por ejemplo, con un piso en los escenarios de Niño para los giros con proveedor en zonas de alta exposición); si no, el término de exposición multiplica un golpe de 0. λ no tiene fuente: es un supuesto que se puede calibrar con la caída de 2017 en El Porvenir si la Caja tiene datos de su cartera de calzado.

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

*(Hecho el 04/12/2026 con las series del BCRP: `DataContext.income_volatility`, estimado por el modelo bayesiano de la §2.12. Esas σ son de agregados por sector y quedan por debajo de las de un negocio individual; ENAHO o los datos de la Caja siguen siendo la mejor fuente para calibrarlas.)*

### 2.10 Cartera sintética (`portfolio_loans`)
No es un campo del `DataContext`: es la cartera que usan `POST /portfolio/simulation`, `GET /planning/zones` y `GET /exposure` mientras no lleguen los datos de la Caja. **Ningún crédito es real** y la API lo avisa en `notices`.

**Resultado (03/12/2026, `scripts/synthetic_portfolio.py`, semilla 2026):** 600 créditos en 46 distritos y 26 giros, S/ 8.2 millones, 86.2 % sin RUC.
- **Zona:** proporcional a las empresas activas del padrón SUNAT (`zones.parquet`).
- **Giro:** según la mezcla de giros **de esa zona** (`sunat_companies.parquet`). `other_business` (el 50 % del padrón, nombres que no dicen el rubro) no entra: se supone que se reparte como los giros identificados. Una zona sin giros identificados usa la mezcla de toda la región. Calzado y cuero son el 7.3 % de los giros identificados de El Porvenir y el 0.3 % de los de Trujillo.
- **Sin RUC (`has_ruc = false`): 86.8 %**, la informalidad de las mypes en 2024 (ComexPerú, *Las micro y pequeñas empresas en el Perú. Resultados en 2024*, con la ENAHO 2024 del INEI; informal = sin RUC). No hay cifra publicada para La Libertad: los departamentos van del 83 % al 93.5 % (Piura), y La Libertad no está entre los más ni los menos informales. Se usa la nacional.
- **Monto, plazo, tasa y perfil:** la misma lógica que `demo_portfolio`: monto lognormal con mediana de S/ 12 000 (de S/ 3 000 a S/ 40 000), plazos de 6 a 24 meses, TEA del 28 % al 42 %, y el ingreso se dimensiona para que la cuota sea del 20 % al 38 % del saldo neto (el experto pide 30-40 %). Meses fuertes y flojos: los 3 más altos y los 3 más bajos de la temporada BCRP del giro (§2.1). Sin meses sin ingreso.
- **Vigente en diciembre de 2026:** cada crédito empezó en uno de los meses de su plazo que terminan en 2026-12, para que todos tengan saldo en la planificación.
- **Tamaño:** se midió en esta máquina (8 núcleos, mediana de 3, escenario `strong_nino`). `POST /portfolio/simulation` crece lineal, unos 4 ms por crédito; `GET /planning/zones` no pasa de 0.03 s.

  | Créditos | `/portfolio/simulation` | `/planning/zones` |
  | --- | --- | --- |
  | 300 | 1.3 s | 0.01 s |
  | **600** | **2.4 s** | **0.02 s** |
  | 800 | 3.2 s | 0.02 s |
  | 1000 | 4.1 s | 0.02 s |

  Se eligió 600: deja margen para un VPS más lento que esta máquina.
- **Supuestos discutibles:** los clientes sin RUC siguen la mezcla de giros de las empresas con RUC 20 (no hay padrón de informales); el padrón ubica cada empresa por su domicilio fiscal, así que el Cercado de Trujillo recibe el 49 % de la cartera y construcción (que incluye los consorcios) es el giro más común; montos y perfiles no cambian con el RUC.
- **Privacidad:** sin nombres, DNI ni RUC; solo `has_ruc`.
- **Salidas:** `data/processed/portfolio.parquet` y la copia versionada `data/fallback/portfolio.json`. `scripts/load_portfolio.py` las carga en Supabase (`portfolio_loans`, migración `20261203000005_portfolio`).
- **Al arrancar** (`app/datasets/portfolio.py`), la API busca la cartera en este orden: Supabase, el Parquet, el JSON y, si no hay ninguno, la cartera en memoria de `demo_portfolio`. Los créditos con un giro o una zona fuera del catálogo cargado se descartan y se avisan.

### 2.11 Actividad principal de la zona (`zone_main_activity`)
Decisión 3 de la [entrevista sobre el ciclo del negocio](../entrevista-ciclo-negocio.md): el perfil depende de la zona, de **la actividad principal de la zona** y del rubro ("en una zona agrícola, hasta la bodega sigue la cosecha"). Desde el 04/12/2026 entra al `DataContext` como `zone_season` (`ZoneSeason`).

**Resultado (03/12/2026, `scripts/zone_main_activity.py`):**
- **Mezcla de giros** de cada zona con el padrón SUNAT (§2.9), **sin `other_business`**: participación = empresas del giro ÷ empresas con giro identificado.
- **Actividad principal:** el giro con más empresas, su participación y su sector BCRP. Si hay empate, gana el id menor. También van las **3 principales** (`top3`, texto JSON) y la **concentración** HHI = Σ participación², que va de 1/26 (todos los giros por igual) a 1 (un solo giro).
- **Temporada de la zona:** f_zona(m) = Σ_g participación_g × f_sector(g)(m), con los factores de §2.1. Tiene 12 factores de promedio 1, y su **amplitud** es máx − mín. Un giro sin serie de su sector aporta una temporada plana.
- **Confiabilidad:** `reliable = true` si la zona tiene **al menos 30 empresas con giro identificado**. Con 30 empresas, el error estándar de una participación de 0.3 es de unos 0.08; con 5 empresas sube a 0.2, y una sola empresa cambia la actividad principal. **34 de las 84 zonas son confiables**; reúnen el 98 % de las empresas identificadas. Las 3 zonas sin empresas identificadas (La Cuesta, Paranday y Uchumarca) quedan sin actividad principal, con HHI 0 y temporada plana.
- **Salidas:** `zone_main_activity.parquet` (`zone`, `main_business_type`, `main_share`, `main_sector`, `top3`, `hhi`, `seasonal_amplitude`, `identified_companies`, `total_companies`, `reliable`) y `zone_activity_seasonality.parquet` (`zone`, `month`, `factor`), con su copia en `data/fallback/` (`export_fallback.py`). `app/datasets/zone_activity.py` las lee con `load_zone_activity(data_dir)`, que devuelve un `dict[str, ZoneActivity]`. Si no hay tabla, devuelve un diccionario vacío.

| Zona | Actividad principal (part.) | Sector | 3 principales | HHI | Amplitud | Empresas ident. | Confiable | w propuesto |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| El Porvenir | Construcción (0.28) | `construction` | construcción 0.28 · transporte 0.17 · comercio 0.11 | 0.138 | 0.252 | 995 | sí | 0.14 |
| Trujillo | Construcción (0.27) | `construction` | construcción 0.27 · serv. profesionales 0.14 · comercio 0.13 | 0.128 | 0.256 | 10 361 | sí | 0.13 |
| Chocope | Transporte (0.21) | `services` | transporte 0.21 · construcción 0.18 · agrícola 0.14 | 0.125 | 0.218 | 57 | sí | 0.11 |
| Virú | Transporte (0.24) | `services` | transporte 0.24 · construcción 0.19 · agrícola 0.18 | 0.144 | 0.211 | 369 | sí | 0.12 |
| Huamachuco | Construcción (0.46) | `construction` | construcción 0.46 · transporte 0.17 · comercio 0.08 | 0.258 | 0.344 | 747 | sí | 0.34 |
| Huaso | Agrícola (0.50) | `agriculture` | agrícola 0.50 · automotriz 0.25 · construcción 0.25 | 0.375 | 0.486 | 4 | **no** | 0 |

**Lo que muestra (y sus límites):**
- **La construcción encabeza 23 de las 34 zonas confiables.** En la temporada de la zona domina su pico de diciembre (1.42, la ejecución de la inversión pública), así que **31 de las 34 zonas confiables tienen el pico en diciembre** y casi todas el valle en enero. El padrón solo cuenta personas jurídicas (RUC 20), cuenta los `CONSORCIO` de obra pública como construcción y ubica cada empresa por su domicilio fiscal. Por eso el agro de Virú y Chocope (Chavimochic) solo llega al tercer lugar. Solo 3 zonas confiables tienen el agro como actividad principal: Paiján, Pacanga y Pueblo Nuevo. En esas tres, el pico de la temporada cae en mayo.
- Para ver el ciclo agrícola, hay que ir a zonas chicas como Huaso, Marcabal o Charat, con amplitud de 0.49 a 0.93, pero tienen menos de 15 empresas y quedan marcadas como poco confiables.
- Fuera de las zonas sin datos, el HHI de las zonas confiables va de 0.11 a 0.38 (mediana de 0.15) y la amplitud, de 0.15 a 0.41 (mediana de 0.26).

**Propuesta para Matías (`monthly_factors`).** Se mezclan las dos temporadas en forma lineal, antes de aplicar los meses fuertes y flojos que declara el cliente (`season.py`). La mezcla conserva el promedio 1.

```python
# f_giro: temporada del giro (ctx.seasonality); f_zona: ZoneActivity.seasonality
w = 0.0 if not zone.reliable else (
    W_MAX * min(1.0, zone.hhi / HHI_REF) * min(1.0, zone.seasonal_amplitude / AMPLITUDE_REF)
)
f_cliente = (1 - w) * f_giro + w * np.asarray(zone.seasonality)
```

- **`W_MAX = 0.5`:** el giro del cliente siempre pesa al menos la mitad.
- **`HHI_REF = 0.25`:** desde ese HHI, las guías de fusiones de EE. UU. (DOJ/FTC, 2010) consideran que un mercado está muy concentrado. Si la zona depende de una actividad, pesa más.
- **`AMPLITUDE_REF = 0.5`:** cerca de la mitad de la amplitud del agro (0.92). Una zona de temporada plana casi no pesa y no aplana la temporada del giro.
- **Una zona poco confiable no pesa (`w = 0`).**

Con los datos actuales, `w` va de 0.09 a 0.41 en las zonas confiables (mediana de 0.15). Ejemplos:
- Una **bodega en Huamachuco** (`retail`, w = 0.34) pasa de una amplitud de 0.15 a 0.22 y suma el pico de diciembre.
- Un **zapatero en El Porvenir** (w = 0.14) baja de 0.23 a 0.20: la mezcla lineal suaviza un poco la temporada del giro cuando la de la zona es distinta.

Los tres parámetros son supuestos y van en `Parameters`. Requiere agregar `zone_activity` (o solo los factores y `w` por zona) a `contract.py` y leerla en `context.py`.

**Variante (implementada el 04/12/2026 en `season.zone_season_weight` y `season.client_seasonality`; `zone_activity.zone_seasons()` arma `DataContext.zone_season`):** como la construcción del padrón no representa el ingreso de los hogares de la zona, `w` podría aplicarse solo cuando el sector principal es productivo y estacional (`agriculture`, `agroexport`, `fishing`, `livestock`). Así se cumple la idea de la entrevista: la demanda local sigue la cosecha o la pesca. Con el padrón actual, solo la cumplen Paiján (w = 0.09), Pacanga (0.22) y Pueblo Nuevo (0.18). Para que el agro aparezca en más zonas hay que contar los negocios informales: Overture, `places` por distrito (§2.4), o la cartera de la Caja.

### 2.12 Modelo bayesiano de la temporada y la volatilidad (`sector_seasonality_bayes`, `sector_income_volatility`)
Pendiente del Bloque 3 de Matías: el modelo jerárquico bayesiano (PyMC), **ajustado fuera de línea** con `scripts/bayes_seasonality.py`. El motor solo lee sus parámetros; **nunca se muestrea durante una petición**. PyMC está en el grupo `bayes` de `pyproject.toml` (no en `dev`, ni en `etl`, ni en la imagen de la API) y solo se importa dentro del script.

**Alcance.** El nivel jerárquico es el **sector del BCRP** (el `bcrp_sector` de cada giro), no la zona: no hay datos de ingreso por zona para estimar un nivel zonal. La zona ya entra al motor por otra vía (`season.client_seasonality` mezcla la temporada de la actividad principal de la zona, §2.11). Es el límite principal del modelo.

**Datos.** Las series mensuales de `bcrp_series.parquet` (salida de `bcrp_sectors.py`, que las baja de la API BCRPData). Cada observación es el cociente de un mes contra el promedio móvil centrado de 12 meses, con los mismos años excluidos (2017, 2020, 2021, 2023) que `sector_seasonality`: la función `bcrp_sectors.seasonal_ratios` es la misma que usa `seasonal_factors`. En total, 15 sectores, 2 318 observaciones (25 meses atípicos fuera, ver abajo) y 234 pares sector-año. El log del cociente se centra en cero por sector (el promedio de los cocientes es 1, pero el de sus logs queda algo por debajo de 0).

**Meses atípicos.** Antes de ajustar, se descarta el mes que se aleja de la mediana de su mes calendario más de 5 desvíos robustos del sector (MAD × 1.4826, `typical_months`). Son paros, cambios de base o errores de la serie, no temporada ni ruido del negocio: en calzado, tres meses con caídas de 70 % a 75 % en un solo mes inflaban su σ mensual de 0.22 a 0.32 y movían sus factores de temporada hasta 0.10. Pesca no cambia (0.35): su variación es real, por las vedas. El filtro no toca series sin ruido.

**Modelo.** Para el sector *s*, el mes calendario *m* y el año *y*:

```text
log(cociente) = efecto_mes[s, m] + efecto_año[s, y] + ruido
efecto_mes[s, :] ~ Normal(μ, τ)          con suma cero por sector
efecto_año[s, y] ~ Normal(0, σ_año[s])
ruido            ~ Normal(0, σ_mes[s])
```

Los efectos mensuales se encogen hacia el patrón común μ (*partial pooling*): un sector con pocos meses informativos se parece al patrón común, y uno con una temporada clara se aleja de él. τ mide cuánto se aleja un sector del patrón común. En PyMC se usa `ZeroSumNormal` para μ y para el desvío de cada sector, en parametrización no centrada.

| Parámetro | Prior | Por qué |
| --- | --- | --- |
| μ (12 meses, suma cero) | `ZeroSumNormal(σ = 0.3)` | Patrón común débil: meses de hasta ±30 % |
| τ | `HalfNormal(0.15)` | Un sector se aleja del patrón común en unos 15 % |
| σ_año[s] | `HalfNormal(0.15)` | Año mejor o peor: unos puntos porcentuales |
| σ_mes[s] | `HalfNormal(0.3)` | Ruido mensual: hasta un tercio en series volátiles |

**Ajuste.** NUTS, semilla 2026, 4 cadenas × 2 000 muestras tras 2 000 de calentamiento, `target_accept = 0.95`. Tarda 168 s en el VPS (8 núcleos). Diagnósticos del ajuste del 04/12/2026:

| Diagnóstico | Valor | Criterio |
| --- | --- | --- |
| R-hat máximo | 1.006 | < 1.01 |
| ESS *bulk* mínimo | 1 412 | > 400 |
| ESS *tail* mínimo | 1 966 | > 400 |
| Divergencias | 0 | 0 |
| τ (media posterior) | 0.139 | — |

Con 1 000 muestras y 1 500 de calentamiento, el R-hat máximo era 1.015 (por encima de 1.01), por eso los valores por defecto son los de arriba.

**Salidas** (`data/processed/` y, en JSON, `data/fallback/`; las dos están en `export_fallback.py`):
- `sector_seasonality_bayes` (`sector`, `month`, `factor`, `factor_sd`): `factor` es el exponencial del efecto mensual posterior medio, normalizado a promedio 1; `factor_sd` es su desviación posterior.
- `sector_income_volatility` (`sector`, `sigma_month`, `sigma_year`): medias posteriores de σ_mes y σ_año, en log (la misma escala que el `sigma` del lognormal de media 1 de `simulation.py`), acotadas a (0, 0.99]. **Son la volatilidad de un agregado, no de un negocio** (ver abajo); el motor solo usa su valor relativo entre sectores.

**Cómo las lee el motor.**
- **Temporada:** `datasets/context.py` usa `sector_seasonality_bayes` como fuente principal; el sector que no esté ahí, o cuya serie no pase la validación, usa `sector_seasonality`.
- **Volatilidad:** `datasets/context.py` convierte la tabla en `DataContext.income_volatility` (giro → (σ_mes, σ_año)) con la volatilidad **relativa**: σ del giro = constante del motor × (σ del sector ÷ promedio de los sectores), con ese factor acotado a [0.5, 1.5] (el tope era 2 hasta el 04/12/2026: con él, calzado y pesca llegaban a ±40 % mensual). `simulation.py` usa ese par y, si el giro no está (o no hay tabla), las constantes `SIGMA_MONTH = 0.20` y `SIGMA_YEAR = 0.10`. Sin la tabla no se avisa como supuesto. Se descartan las filas con σ no finito, no positivo o de 0.99 o más.

**Resultado por sector** (amplitud = máximo − mínimo de los 12 factores):

| Sector | Amplitud actual | Amplitud bayesiana | Máx. cambio en un mes | `factor_sd` medio | σ mensual | σ anual | σ mes del motor | σ año del motor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `agriculture` | 0.925 | 0.912 | 0.009 | 0.016 | 0.062 | 0.007 | 0.125 | 0.054 |
| `livestock` | 0.061 | 0.061 | 0.000 | 0.004 | 0.017 | 0.002 | 0.100 | 0.050 |
| `agroexport` | 0.606 | 0.557 | 0.030 | 0.043 | 0.158 | 0.035 | 0.318 | 0.200 |
| `fishing` | 1.337 | 0.948 | 0.243 | 0.079 | 0.345 | 0.037 | 0.400 | 0.200 |
| `manufacturing` | 0.116 | 0.115 | 0.001 | 0.006 | 0.024 | 0.004 | 0.100 | 0.050 |
| `footwear` | 0.230 | 0.247 | 0.031 | 0.072 | 0.317 | 0.039 | 0.400 | 0.200 |
| `apparel` | 0.109 | 0.112 | 0.004 | 0.018 | 0.071 | 0.017 | 0.142 | 0.128 |
| `bakery` | 0.195 | 0.195 | 0.001 | 0.012 | 0.044 | 0.008 | 0.100 | 0.058 |
| `furniture` | 0.244 | 0.237 | 0.004 | 0.023 | 0.087 | 0.010 | 0.175 | 0.075 |
| `printing` | 0.194 | 0.187 | 0.008 | 0.030 | 0.118 | 0.010 | 0.237 | 0.075 |
| `metalworking` | 0.160 | 0.155 | 0.007 | 0.025 | 0.097 | 0.015 | 0.194 | 0.111 |
| `construction` | 0.603 | 0.597 | 0.005 | 0.013 | 0.048 | 0.004 | 0.100 | 0.050 |
| `retail` | 0.149 | 0.148 | 0.001 | 0.010 | 0.037 | 0.003 | 0.100 | 0.050 |
| `services` | 0.163 | 0.163 | 0.000 | 0.003 | 0.012 | 0.001 | 0.100 | 0.050 |
| `tourism` | 0.143 | 0.139 | 0.002 | 0.016 | 0.055 | 0.008 | 0.111 | 0.062 |

Constantes del motor: σ mensual 0.20 y σ anual 0.10; las dos últimas columnas son lo que usa el motor para ese sector (promedio de los sectores: σ mensual 0.0995 y σ anual 0.0133).

**Lectura y límites.**
- **La temporada casi no cambia:** el encogimiento solo se nota donde la serie es muy ruidosa. `fishing` baja de una amplitud de 1.34 a 0.95 (hasta 0.24 en un mes); los otros 14 sectores cambian menos de 0.04 en cualquier mes.
- **Por qué no se usan los σ absolutos.** Las series del BCRP son agregados nacionales (o de toda La Libertad): suman miles de negocios y el ruido individual se cancela. Por eso los σ estimados (13 de 15 sectores por debajo de 0.20 mensual, σ anual entre 0.001 y 0.039) describen un agregado, no a un microempresario, y su uso directo dejaría la presión de pago y la P(atraso) casi en 0 en todos los casos, algo poco creíble. Además, el promedio móvil de 12 meses ya absorbe casi todo el nivel del año, y σ_año sale casi 0. Lo que sí informa el modelo es **qué sectores son más volátiles que otros**; el **nivel** sigue siendo el supuesto documentado (0.20 y 0.10), y la tabla solo lo escala por sector entre 0.5 y 2 veces. Calibrar el nivel requiere datos de negocios individuales (ENAHO o la Caja, §2.8).
- No hay nivel por zona ni por giro dentro del sector: todos los giros de un sector comparten temporada y σ.

Uso (desde `backend/`; después de `bcrp_sectors.py`):

```bash
uv run --group bayes python -m scripts.bayes_seasonality   # ≈ 3 min con 4 núcleos
uv run python scripts/export_fallback.py
```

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
