# Fuentes de datos para el ETL

**Para:** Jeffry · **De:** Matías (motor)

Hoy el motor corre con un `ContextoDatos` **sintético** (`backend/tests/conftest.py`). Todos sus números son inventados para poder programar. En la demo, cada número tiene que salir de una fuente que podamos nombrar si el jurado pregunta "¿de dónde sale este 40 %?".

Este documento dice, **campo por campo del `ContextoDatos`**, de dónde sacar el dato, cómo calcularlo y qué usar si no llega a tiempo. El motor no cambia: solo lee lo que tú armes en `app/datos/contexto.py`.

> **URLs:** las marcadas con ✅ salen de la propuesta o son portales conocidos. Las marcadas con ⚠️ hay que comprobarlas antes de escribir el script.

---

## 1. Resumen

| Campo del `ContextoDatos` | Fuente principal | Script | Bloque | Si no llega a tiempo |
| --- | --- | --- | --- | --- |
| `estacionalidad` | BCRP (series de La Libertad por sector) + MIDAGRI | `bcrp_sectores.py`, `midagri_calendario.py` | 1 | Series nacionales por sector (INEI/BCRP) |
| `prob_base` | ICEN (IGP) | `icen.py` | 1 | Tabla fija documentada como supuesto |
| `ajuste_enfen` | Comunicados ENFEN | `enfen_estado.py` | 1 | Multiplicadores fijos documentados |
| `exposicion_zona` | CENEPRED / SIGRID | `cenepred.py` | 2 | Exposición por defecto; zonas de 2017 (INGEMMET) en alta |
| `riesgo_zona_mes` | SENAMHI PISCO + exposición | `pisco_lluvia.py` | 2 | Noviembre a abril fijo × exposición |
| `golpe` | BCRP (años análogos 1998, 2017, 2023) | `golpe_analogos.py` (nuevo) | 2 | Tabla fija documentada como supuesto |
| `rubro_proveedor` | Padrón SUNAT + tabla manual | `sunat_padron.py` | 3 | Cada giro es su propio proveedor |
| Catálogo de giros y zonas | Padrón SUNAT (ya descargado el 24/11/2026) | `sunat_padron.py` | 1 | — |
| Variabilidad del ingreso (σ) | BCRP / ENAHO / datos de la Caja | `variabilidad.py` (nuevo) | 2 | Constantes actuales de `simulacion.py` |

---

## 2. Detalle por campo

### 2.1 `estacionalidad`: 12 factores por giro (promedio 1.0)
**Fuentes:**
- **BCRP**: *Síntesis de Actividad Económica de La Libertad* (mensual, sucursal Trujillo) y **BCRPData** ✅ `https://estadisticas.bcrp.gob.pe/estadisticas/series/`. Tiene series regionales mensuales por sector (agropecuario, pesca, minería, etc.) y API para descargarlas.
- **MIDAGRI SIEA** ⚠️ `https://siea.midagri.gob.pe/`: calendario de siembras y cosechas y producción mensual por cultivo en La Libertad. Sirve para los giros agrícolas.
- **MINCETUR** ⚠️ (estadísticas de turismo): arribos y pernoctaciones mensuales en La Libertad, para turismo de playa.
- Para comercio, si no hay serie regional: el índice mensual del sector comercio de INEI (*Producción Nacional*) ⚠️, aclarando que es nacional.

**Cálculo:**
1. Tomar al menos 5 años de serie mensual. **Excluir los años de Niño** (1998, 2017, 2023) para quedarse con la temporada de un año normal.
2. Dividir cada mes entre el promedio móvil de 12 meses centrado (quita la tendencia).
3. Promediar por mes calendario y normalizar para que los 12 factores promedien 1.0.
4. Cada giro del catálogo SUNAT usa la serie de su sector (`giro_sector`).

**Salida:** `estacionalidad_giro.parquet` (`giro`, `mes`, `factor`, `fuente`, `serie_id`).

**Extra para el agro:** los meses entre siembra y cosecha del calendario MIDAGRI sirven como sugerencia de `meses_sin_ingreso` para el formulario y el agente.

### 2.2 `prob_base`: probabilidad base de cada escenario
**Fuente:** **ICEN** (Índice Costero El Niño, IGP), serie mensual desde 1950. La propuesta dice "ubicar el archivo vigente" ⚠️.

**Cálculo:**
1. Para cada verano (diciembre a abril), tomar el valor máximo del ICEN.
2. Clasificarlo con las categorías del ENFEN ⚠️ (comprobar los umbrales en la nota técnica del ENFEN): neutra, cálida débil o moderada, fuerte, extraordinaria.
3. Asignarlo a nuestro escenario: neutra → `normal`, débil o moderada → `lluvias_fuertes`, fuerte → `nino_fuerte`, extraordinaria → `nino_extraordinario`.
4. `prob_base` = frecuencia histórica de cada escenario.

**Salida:** `prob_base.parquet` (`escenario`, `probabilidad`, `n_anios`, `periodo`).

### 2.3 `ajuste_enfen`: cómo cambian las probabilidades según el estado
**Fuente:** **comunicados oficiales del ENFEN** ✅ `https://www.gob.pe/institucion/senamhi/colecciones/1308-comunicados-enfen` (PDF; leer con `pdfplumber`).

**Cálculo:** hay que comprobar si los comunicados traen una **tabla de probabilidades por magnitud** del Niño costero para el verano. Si la traen:
- `ajuste_enfen[estado][escenario] = prob_enfen[escenario] / prob_base[escenario]`. Así no cambia el contrato y usamos la probabilidad oficial.
- Guardar el estado vigente (`no_activo`, `vigilancia`, `alerta`), la fecha y el número de comunicado en Supabase, con copia en `data/fallback/`.

Si no traen esa tabla: multiplicadores fijos por estado, documentados como supuesto.

**Salida:** `ajuste_enfen.parquet` + tabla `estado_enfen` en Supabase.

### 2.4 `exposicion_zona`: peligro de inundación o huaico por distrito (0 a 1)
**Fuentes:**
- **CENEPRED / SIGRID** ✅ `https://sigrid.cenepred.gob.pe/`: capas de susceptibilidad a inundación y a movimientos en masa (huaicos).
- **INGEMMET**, estudio de la quebrada San Ildefonso ✅ `https://app.ingemmet.gob.pe/biblioteca/pdf/Repo-1937-31.pdf`: zonas afectadas en 2017, para validar.
- **Overture Maps** (ya descargado, versión del 18/11/2026): ubicación de negocios.

**Cálculo:** por distrito, la proporción de **negocios** (Overture) en zonas de susceptibilidad alta o muy alta. Si no se cruzan puntos, usar la proporción de área. Si hay dos capas, tomar el máximo. Validación: El Porvenir, Florencia de Mora, Trujillo y Víctor Larco (afectados en 2017) deben salir altos.

**Salida:** `exposicion_zona.parquet` (`zona`, `exposicion`, `metodo`) + GeoJSON para `GET /exposicion`.

### 2.5 `riesgo_zona_mes`: probabilidad de impacto por zona y mes
**Fuente:** **SENAMHI PISCO**, lluvia mensual en grilla desde 1981, en NetCDF. Se suele descargar del IRI Data Library ⚠️ (`iridl.ldeo.columbia.edu`, colección SENAMHI PISCO).

**Cálculo:**
1. Lluvia promedio por mes en la grilla de cada distrito → forma de la temporada de lluvias (0 a 1).
2. `riesgo_zona_mes = exposicion_zona × forma_lluvias`, como dice tu bloque 2.

**Si no llega:** noviembre a abril con la forma fija de la fixture × exposición.

**Salida:** `riesgo_zona_mes.parquet` (`zona`, `mes`, `riesgo`).

### 2.6 `golpe`: cuánto cae el ingreso de cada giro en cada escenario
**Fuente:** **series mensuales del BCRP por sector en La Libertad** (las mismas de 2.1), en los **años análogos**.

**Cálculo:**
1. Clasificar 1998, 2017 y 2023 en nuestros escenarios con el ICEN (2.2). No asumir la categoría: usar la del índice.
2. Para cada sector: `caída = 1 − (valor real de enero a abril del año análogo) / (valor esperado sin Niño)`. El valor esperado es el mismo período del año anterior, ajustado por la tendencia.
3. Si un escenario no tiene año análogo, interpolar entre los vecinos y marcarlo como supuesto.

**Respaldo para contar en la demo:** Andina reporta S/ 2,491 millones en deudas mype reprogramadas por el Niño de 2017 ✅.

**Salida:** `golpe.parquet` (`escenario`, `sector`, `caida`, `anio_analogo`).

### 2.7 `rubro_proveedor`: contagio por proveedores (bloque 3)
**Fuente:** padrón SUNAT (rubros por distrito) + una **tabla manual corta** (por ejemplo, calzado ← curtiembre y cuero). Solo para los giros de la demo.

### 2.8 Variabilidad del ingreso (propuesta nueva)
Hoy `simulacion.py` usa constantes inventadas: ±20 % de un mes a otro y ±10 % de un año a otro. Se pueden calibrar así:
- **Variación anual por giro:** desviación estándar del crecimiento interanual de la serie BCRP de su sector.
- **Variación mensual:** **INEI ENAHO** ✅ `https://proyectos.inei.gob.pe/microdatos/` (ingresos de independientes por oficio; falta ver si alcanza la muestra para La Libertad) o el historial de los datos sintéticos de la Caja.

**Esto requiere agregar un campo al `ContextoDatos`** (por ejemplo, `sigma_anual: dict[str, float]`). Lo vemos juntos como cambio de `tipos.py`.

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

- Cada Parquet lleva las columnas **`fuente`** y **`fecha_descarga`**. Así, si el jurado pregunta, mostramos de dónde sale cada número.
- Todo valor que no salga de una fuente se marca como **`supuesto`** en la columna `fuente`. Así sabemos qué falta.
- **Cobertura total:** todo giro y toda zona del catálogo tienen valor en cada campo. Si falta alguno, se usa el de su sector o un valor por defecto documentado (ya lo dice el contrato).
- **Privacidad:** de SUNAT solo se guardan agregados por zona y rubro, nunca RUC ni razón social.

## 5. Orden sugerido

1. **Bloque 1:** `estacionalidad` (BCRP), `prob_base` (ICEN) y `ajuste_enfen` (ENFEN). Con eso el motor deja de usar la fixture en lo que se ve en la demo.
2. **Bloque 2:** `exposicion_zona` (CENEPRED), `riesgo_zona_mes` y `golpe` (años análogos). Son lo que necesitan el plan B y la alerta temprana.
3. **Si sobra tiempo:** PISCO, variabilidad calibrada y contagio por proveedores.
