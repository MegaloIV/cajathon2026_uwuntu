# Validación del motor con contexto real

Fecha: 2026-12-03T16:07:04-05:00.

Fuente: `backend/data/fallback/*.json` (ocho tablas; copia temporal sin Parquet), cargadas con `app.datasets.context.load_data`, igual que la API. No se usa el contexto de demostración.

Catálogo: **27 giros × 84 zonas = 2268 combinaciones**, tres perfiles: **6804 ejecuciones**.

Préstamo: S/ 15 000, 12 meses, TEA 0.35, inicio 2027-01, ENFEN `alert`. Ingreso/gastos: holgado 8000/2500, medio 6000/2500, ajustado 5000/2500. Sin meses declarados; otros ingresos y deudas: 0.

Parámetros por defecto de `app/config.py`, sin .env ni entorno: `late_epsilon=0.1`, `surplus_alpha=0.6`, `capacity_beta=0.3`, `zone_alert_threshold=0.3`, `total_cost_cap=0.05`, `seed=2026`, `n_paths=200`.

Tiempo total del barrido: **239.17 s**; máximo por ejecución del motor: **0.188549 s** (giro=automotive, zona=la_esperanza, perfil=ajustado). El total incluye carga, validaciones y diagnóstico; excluye escritura del reporte.

## Garantías

| Garantía | Resultado |
| --- | --- |
| 3 cronogramas | OK |
| VP ≥ VP fijo | OK |
| Cuota mínima fuera de gracia | OK |
| VP aceptado ≥ VP fijo | OK |
| Plan B mejora strong_nino | OK |
| Plan B en zona de riesgo | OK |
| Tiempo < 5 s | OK |
| Ejecución sin excepciones | OK |

VP recalculado desde las cuotas y contrastado con el informado; tolerancia numérica de S/ 1e-9. Se revisan también las cuotas aceptadas del plan B. Su riesgo usa la métrica del motor, condicionada a aceptación. Estos perfiles no declaran gracia; el ENFEN está en alerta en todos los casos.

## Expectativas por perfil

| Perfil | Mejora normal | Empate | Empeora | Con plan B |
| --- | ---: | ---: | ---: | ---: |
| holgado | 840 | 1344 | 84 | 319 |
| medio | 2268 | 0 | 0 | 483 |
| ajustado | 2100 | 84 | 84 | 529 |

## Avisos del estacional

| Perfil | Relajó ε | Solo capacidad | Supera capacidad | Fijo | Sin aviso |
| --- | ---: | ---: | ---: | ---: | ---: |
| holgado | 84 | 0 | 0 | 0 | 2184 |
| medio | 84 | 0 | 84 | 0 | 2100 |
| ajustado | 84 | 0 | 2184 | 0 | 0 |

## Diez giros con más casos sin mejora

Orden por cantidad de casos (zona × perfil), desempate por id. Diagnóstico probable, no causal: amplitud = máximo/mínimo de los 12 factores; sin temporada marcada si < 1.2. Empates y empeoramientos usan P(atraso) empírica con 200 trayectorias (resolución 0.005).

| Giro | Casos | Amplitud | Causa (casos) |
| --- | ---: | ---: | --- |
| livestock — Pecuario y avícola | 168 | 1.063 | ajustado: sin temporada marcada; supera capacidad; empeora (P fijo=0.83, P estacional=0.84): 84; holgado: sin temporada marcada; empate (P fijo=0.025, P estacional=0.025): 84 |
| apparel — Confecciones y textil | 84 | 1.115 | holgado: sin temporada marcada; empate (P fijo=0.025, P estacional=0.025): 84 |
| construction — Construcción e inmobiliaria | 84 | 1.741 | holgado: empeora (P fijo=0.065, P estacional=0.08): 84 |
| education — Educación | 84 | 1.172 | holgado: sin temporada marcada; empate (P fijo=0.025, P estacional=0.025): 84 |
| fishing — Pesca y acuicultura | 84 | 3.961 | ajustado: supera capacidad; empate (P fijo=1, P estacional=1): 84 |
| food_processing — Molinos y alimentos procesados | 84 | 1.122 | holgado: sin temporada marcada; empate (P fijo=0.025, P estacional=0.025): 84 |
| furniture — Muebles y carpintería | 84 | 1.283 | holgado: empate (P fijo=0.02, P estacional=0.02): 84 |
| health — Salud y farmacia | 84 | 1.172 | holgado: sin temporada marcada; empate (P fijo=0.025, P estacional=0.025): 84 |
| lodging_tourism — Hospedaje y turismo | 84 | 1.151 | holgado: sin temporada marcada; empate (P fijo=0.02, P estacional=0.02): 84 |
| manufacturing_other — Otras industrias | 84 | 1.122 | holgado: sin temporada marcada; empate (P fijo=0.025, P estacional=0.025): 84 |

Zonas con plan B: **75**. Conteos por perfil: holgado / medio / ajustado.

- agallpampa — Agallpampa: 2 / 8 / 2.
- alto_trujillo — Alto Trujillo: 6 / 7 / 13.
- ascope — Ascope: 6 / 6 / 9.
- bambamarca — Bambamarca: 1 / 8 / 1.
- bolivar — Bolívar: 5 / 3 / 1.
- buldibuyo — Buldibuyo: 3 / 2 / 1.
- cachicadan — Cachicadán: 1 / 2 / 1.
- carabamba — Carabamba: 4 / 4 / 8.
- casa_grande — Casa Grande: 6 / 7 / 11.
- cascas — Cascas: 6 / 7 / 9.
- chao — Chao: 6 / 6 / 11.
- charat — Charat: 4 / 4 / 8.
- chepen — Chepén: 6 / 11 / 8.
- chicama — Chicama: 6 / 7 / 13.
- chillia — Chillia: 4 / 3 / 2.
- chocope — Chocope: 2 / 6 / 11.
- chugay — Chugay: 1 / 5 / 1.
- cochorco — Cochorco: 6 / 4 / 9.
- condormarca — Condormarca: 1 / 2 / 0.
- curgos — Curgos: 2 / 6 / 2.
- el_porvenir — El Porvenir: 6 / 7 / 13.
- florencia_de_mora — Florencia de Mora: 6 / 7 / 12.
- guadalupe — Guadalupe: 4 / 9 / 8.
- guadalupito — Guadalupito: 6 / 10 / 2.
- huamachuco — Huamachuco: 5 / 9 / 10.
- huanchaco — Huanchaco: 3 / 11 / 9.
- huaranchal — Huaranchal: 6 / 6 / 9.
- huaylillas — Huaylillas: 3 / 2 / 1.
- huayo — Huayo: 6 / 4 / 9.
- jequetepeque — Jequetepeque: 6 / 7 / 11.
- julcan — Julcán: 2 / 8 / 2.
- la_cuesta — La Cuesta: 3 / 6 / 8.
- la_esperanza — La Esperanza: 6 / 7 / 10.
- laredo — Laredo: 6 / 7 / 12.
- longotea — Longotea: 4 / 8 / 8.
- lucma — Lucma: 6 / 6 / 10.
- mache — Mache: 1 / 3 / 2.
- magdalena_de_cao — Magdalena de Cao: 4 / 8 / 9.
- marcabal — Marcabal: 1 / 5 / 2.
- marmot — Marmot: 4 / 6 / 8.
- moche — Moche: 6 / 7 / 13.
- mollepata — Mollepata: 2 / 6 / 1.
- otuzco — Otuzco: 3 / 9 / 8.
- pacanga — Pacanga: 6 / 6 / 10.
- pacasmayo — Pacasmayo: 2 / 7 / 10.
- paijan — Paiján: 6 / 7 / 10.
- paranday — Paranday: 6 / 7 / 9.
- parcoy — Parcoy: 5 / 4 / 9.
- pataz — Pataz: 6 / 13 / 12.
- pias — Pías: 3 / 4 / 2.
- poroto — Poroto: 6 / 9 / 10.
- pueblo_nuevo — Pueblo Nuevo: 6 / 6 / 10.
- razuri — Rázuri: 6 / 11 / 8.
- salaverry — Salaverry: 7 / 7 / 11.
- salpo — Salpo: 3 / 8 / 2.
- san_jose — San José: 6 / 7 / 10.
- san_pedro_de_lloc — San Pedro de Lloc: 6 / 7 / 10.
- sanagoran — Sanagorán: 1 / 5 / 1.
- santiago_de_cao — Santiago de Cao: 2 / 7 / 13.
- santiago_de_challas — Santiago de Challas: 3 / 4 / 8.
- santiago_de_chuco — Santiago de Chuco: 2 / 3 / 1.
- sarin — Sarín: 1 / 2 / 1.
- sartimbamba — Sartimbamba: 6 / 5 / 9.
- sayapullo — Sayapullo: 5 / 8 / 1.
- simbal — Simbal: 6 / 8 / 11.
- sinsicap — Sinsicap: 3 / 5 / 1.
- sitabamba — Sitabamba: 5 / 2 / 9.
- tayabamba — Tayabamba: 3 / 15 / 12.
- trujillo — Trujillo: 7 / 10 / 13.
- uchumarca — Uchumarca: 1 / 5 / 1.
- ucuncha — Ucuncha: 2 / 7 / 1.
- urpay — Urpay: 3 / 4 / 1.
- usquil — Usquil: 4 / 7 / 2.
- victor_larco_herrera — Víctor Larco Herrera: 7 / 10 / 13.
- viru — Virú: 7 / 7 / 10.

Reproducir desde `backend/`: `uv run python -m scripts.validate_engine`. El script termina con código 1 si falla una garantía. `scripts/` pertenece a Jeffry; no se modifica el motor.
