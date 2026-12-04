# Validación del motor con contexto real

Fecha: 2026-12-04T04:24:58-05:00.

Fuente: `backend/data/fallback/*.json` (11 tablas y las de actividad de zona; copia temporal sin Parquet), cargadas con `app.datasets.context.load_data`, igual que la API. No se usa el contexto de demostración.

Catálogo: **27 giros × 84 zonas = 2268 combinaciones**, tres perfiles: **6804 ejecuciones**.

Préstamo: S/ 15 000, 12 meses, TEA 0.35, inicio 2027-01, ENFEN `alert`. Ingreso/gastos: holgado 8000/2500, medio 6000/2500, ajustado 5000/2500. Sin meses declarados; otros ingresos y deudas: 0.

Parámetros por defecto de `app/config.py`, sin .env ni entorno: `late_epsilon=0.1`, `surplus_alpha=0.4`, `capacity_beta=0.3`, `zone_alert_threshold=0.3`, `total_cost_cap=0.05`, `seed=2026`, `n_paths=200`.

Tiempo total del barrido: **483.46 s**; máximo por ejecución del motor: **0.280170 s** (giro=manufacturing_other, zona=otuzco, perfil=medio). El total incluye carga, validaciones y diagnóstico; excluye escritura del reporte.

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
| holgado | 0 | 1934 | 334 | 128 |
| medio | 1029 | 988 | 251 | 358 |
| ajustado | 1934 | 0 | 334 | 793 |

## Avisos del estacional

| Perfil | Relajó ε | Solo capacidad | Supera capacidad | Fijo | Sin aviso |
| --- | ---: | ---: | ---: | ---: | ---: |
| holgado | 336 | 0 | 0 | 0 | 1932 |
| medio | 0 | 0 | 2268 | 0 | 0 |
| ajustado | 0 | 0 | 2268 | 0 | 0 |

## Presión de pago

Presión de pago: probabilidad de que alguna cuota supere el excedente de su mes (`p_payment_pressure`), promedio de todas las ejecuciones del perfil. En el plan B (si no se ofrece, es el estacional) se usan las cuotas aceptadas. Ponderada = por la probabilidad de cada escenario con el ENFEN en alerta. El estacional se compara con el fijo por la presión ponderada; el plan B se ofrece solo si baja la presión en `strong_nino` frente al estacional.

| Perfil | Estacional mejora | Empate | Empeora | Plan B no ofrecido |
| --- | ---: | ---: | ---: | ---: |
| holgado | 524 | 1691 | 53 | 1897 |
| medio | 1772 | 95 | 401 | 1667 |
| ajustado | 1628 | 130 | 510 | 1232 |

| Perfil | Cronograma | normal | strong_nino | ponderada |
| --- | --- | ---: | ---: | ---: |
| holgado | fijo | 0.099 | 0.110 | 0.109 |
| holgado | estacional | 0.092 | 0.104 | 0.103 |
| holgado | plan B | 0.092 | 0.102 | 0.101 |
| medio | fijo | 0.218 | 0.245 | 0.238 |
| medio | estacional | 0.195 | 0.216 | 0.212 |
| medio | plan B | 0.195 | 0.213 | 0.210 |
| ajustado | fijo | 0.506 | 0.566 | 0.551 |
| ajustado | estacional | 0.462 | 0.513 | 0.498 |
| ajustado | plan B | 0.462 | 0.507 | 0.497 |

## Diez giros con más casos sin mejora

Orden por cantidad de casos (zona × perfil), desempate por id. Diagnóstico probable, no causal: amplitud = máximo/mínimo de los 12 factores; sin temporada marcada si < 1.2. Empates y empeoramientos usan P(atraso) empírica con 200 trayectorias (resolución 0.005).

| Giro | Casos | Amplitud | Causa (casos) |
| --- | ---: | ---: | --- |
| furniture — Muebles y carpintería | 252 | 1.274 | ajustado: supera capacidad; empeora (P fijo=0.1, P estacional=0.185): 81; ajustado: supera capacidad; empeora (P fijo=0.115, P estacional=0.185): 1; ajustado: supera capacidad; empeora (P fijo=0.135, P estacional=0.18): 1; ajustado: supera capacidad; empeora (P fijo=0.15, P estacional=0.17): 1; holgado: empate (P fijo=0, P estacional=0): 84; medio: supera capacidad; empeora (P fijo=0.015, P estacional=0.02): 3; medio: supera capacidad; empeora (P fijo=0.015, P estacional=0.025): 81 |
| lodging_tourism — Hospedaje y turismo | 252 | 1.147 | ajustado: sin temporada marcada; supera capacidad; empeora (P fijo=0.015, P estacional=0.04): 82; ajustado: sin temporada marcada; supera capacidad; empeora (P fijo=0.02, P estacional=0.03): 1; ajustado: sin temporada marcada; supera capacidad; empeora (P fijo=0.02, P estacional=0.035): 1; holgado: sin temporada marcada; empate (P fijo=0, P estacional=0): 84; medio: sin temporada marcada; supera capacidad; empate (P fijo=0, P estacional=0): 1; medio: sin temporada marcada; supera capacidad; empeora (P fijo=0, P estacional=0.005): 83 |
| printing — Imprenta y artes gráficas | 252 | 1.210 | ajustado: supera capacidad; empeora (P fijo=0.24, P estacional=0.29): 81; ajustado: supera capacidad; empeora (P fijo=0.255, P estacional=0.28): 1; ajustado: supera capacidad; empeora (P fijo=0.26, P estacional=0.27): 1; ajustado: supera capacidad; empeora (P fijo=0.26, P estacional=0.285): 1; holgado: empate (P fijo=0.005, P estacional=0.005): 84; medio: supera capacidad; empeora (P fijo=0.035, P estacional=0.07): 1; medio: supera capacidad; empeora (P fijo=0.035, P estacional=0.075): 81; medio: supera capacidad; empeora (P fijo=0.055, P estacional=0.06): 1; medio: supera capacidad; empeora (P fijo=0.055, P estacional=0.065): 1 |
| bakery — Panadería y pastelería | 168 | 1.217 | holgado: empate (P fijo=0, P estacional=0): 84; medio: supera capacidad; empate (P fijo=0, P estacional=0): 84 |
| food_processing — Molinos y alimentos procesados | 168 | 1.121 | holgado: sin temporada marcada; empate (P fijo=0, P estacional=0): 84; medio: sin temporada marcada; supera capacidad; empate (P fijo=0, P estacional=0): 84 |
| livestock — Pecuario y avícola | 168 | 1.063 | holgado: sin temporada marcada; empate (P fijo=0, P estacional=0): 84; medio: sin temporada marcada; supera capacidad; empate (P fijo=0, P estacional=0): 84 |
| manufacturing_other — Otras industrias | 168 | 1.121 | holgado: sin temporada marcada; empate (P fijo=0, P estacional=0): 84; medio: sin temporada marcada; supera capacidad; empate (P fijo=0, P estacional=0): 84 |
| mining — Minería | 168 | 1.121 | holgado: sin temporada marcada; empate (P fijo=0, P estacional=0): 84; medio: sin temporada marcada; supera capacidad; empate (P fijo=0, P estacional=0): 84 |
| fishing — Pesca y acuicultura | 166 | 2.590 | ajustado: supera capacidad; empeora (P fijo=0.705, P estacional=0.735): 1; ajustado: supera capacidad; empeora (P fijo=0.705, P estacional=0.795): 81; holgado: relajó ε; empeora (P fijo=0.12, P estacional=0.21): 81; holgado: relajó ε; empeora (P fijo=0.125, P estacional=0.21): 2; holgado: relajó ε; empeora (P fijo=0.125, P estacional=0.215): 1 |
| education — Educación | 165 | 1.172 | holgado: sin temporada marcada; empate (P fijo=0, P estacional=0): 84; medio: sin temporada marcada; supera capacidad; empate (P fijo=0, P estacional=0): 81 |

Zonas con plan B: **75**. Conteos por perfil: holgado / medio / ajustado.

- agallpampa — Agallpampa: 0 / 5 / 7.
- alto_trujillo — Alto Trujillo: 3 / 7 / 12.
- ascope — Ascope: 1 / 6 / 13.
- bambamarca — Bambamarca: 0 / 3 / 4.
- bolivar — Bolívar: 0 / 5 / 9.
- buldibuyo — Buldibuyo: 0 / 5 / 5.
- cachicadan — Cachicadán: 1 / 3 / 7.
- carabamba — Carabamba: 1 / 7 / 9.
- casa_grande — Casa Grande: 4 / 7 / 19.
- cascas — Cascas: 1 / 5 / 6.
- chao — Chao: 5 / 4 / 20.
- charat — Charat: 2 / 4 / 16.
- chepen — Chepén: 1 / 6 / 7.
- chicama — Chicama: 4 / 7 / 12.
- chillia — Chillia: 2 / 2 / 5.
- chocope — Chocope: 4 / 6 / 11.
- chugay — Chugay: 1 / 3 / 7.
- cochorco — Cochorco: 2 / 2 / 8.
- condormarca — Condormarca: 0 / 6 / 8.
- curgos — Curgos: 0 / 4 / 7.
- el_porvenir — El Porvenir: 4 / 6 / 14.
- florencia_de_mora — Florencia de Mora: 2 / 6 / 11.
- guadalupe — Guadalupe: 1 / 6 / 14.
- guadalupito — Guadalupito: 4 / 3 / 13.
- huamachuco — Huamachuco: 2 / 3 / 19.
- huanchaco — Huanchaco: 1 / 6 / 12.
- huaranchal — Huaranchal: 3 / 6 / 8.
- huaylillas — Huaylillas: 0 / 5 / 4.
- huayo — Huayo: 2 / 2 / 10.
- jequetepeque — Jequetepeque: 2 / 7 / 11.
- julcan — Julcán: 0 / 6 / 8.
- la_cuesta — La Cuesta: 1 / 6 / 19.
- la_esperanza — La Esperanza: 3 / 8 / 12.
- laredo — Laredo: 3 / 5 / 16.
- longotea — Longotea: 1 / 3 / 10.
- lucma — Lucma: 2 / 6 / 10.
- mache — Mache: 0 / 5 / 4.
- magdalena_de_cao — Magdalena de Cao: 2 / 6 / 14.
- marcabal — Marcabal: 1 / 3 / 8.
- marmot — Marmot: 1 / 5 / 19.
- moche — Moche: 4 / 5 / 16.
- mollepata — Mollepata: 0 / 6 / 7.
- otuzco — Otuzco: 2 / 5 / 10.
- pacanga — Pacanga: 4 / 2 / 9.
- pacasmayo — Pacasmayo: 1 / 6 / 10.
- paijan — Paiján: 3 / 5 / 12.
- paranday — Paranday: 2 / 6 / 11.
- parcoy — Parcoy: 2 / 2 / 9.
- pataz — Pataz: 3 / 5 / 19.
- pias — Pías: 2 / 3 / 13.
- poroto — Poroto: 2 / 5 / 9.
- pueblo_nuevo — Pueblo Nuevo: 3 / 3 / 9.
- razuri — Rázuri: 1 / 6 / 11.
- salaverry — Salaverry: 3 / 5 / 16.
- salpo — Salpo: 0 / 4 / 5.
- san_jose — San José: 2 / 6 / 10.
- san_pedro_de_lloc — San Pedro de Lloc: 2 / 6 / 12.
- sanagoran — Sanagorán: 0 / 3 / 8.
- santiago_de_cao — Santiago de Cao: 2 / 5 / 11.
- santiago_de_challas — Santiago de Challas: 1 / 3 / 3.
- santiago_de_chuco — Santiago de Chuco: 1 / 3 / 4.
- sarin — Sarín: 1 / 3 / 7.
- sartimbamba — Sartimbamba: 2 / 2 / 17.
- sayapullo — Sayapullo: 1 / 7 / 9.
- simbal — Simbal: 1 / 6 / 12.
- sinsicap — Sinsicap: 1 / 6 / 13.
- sitabamba — Sitabamba: 0 / 4 / 5.
- tayabamba — Tayabamba: 2 / 4 / 12.
- trujillo — Trujillo: 4 / 5 / 19.
- uchumarca — Uchumarca: 1 / 3 / 7.
- ucuncha — Ucuncha: 0 / 5 / 7.
- urpay — Urpay: 0 / 3 / 4.
- usquil — Usquil: 2 / 7 / 11.
- victor_larco_herrera — Víctor Larco Herrera: 4 / 5 / 19.
- viru — Virú: 2 / 4 / 9.

Reproducir desde `backend/`: `uv run python -m scripts.validate_engine`. El script termina con código 1 si falla una garantía. `scripts/` pertenece a Jeffry; no se modifica el motor.
