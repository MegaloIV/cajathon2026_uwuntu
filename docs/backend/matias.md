# Tareas de Matías: motor de cálculo

Dueño de: `backend/app/domain/` (salvo `tipos.py`, compartido) y `backend/tests/domain/`. Reparto general y contrato con la API: [README.md](README.md).

**Tu objetivo:** que `generar_cronogramas` devuelva los 3 cronogramas correctos, rápidos (menos de 5 s) y **siempre** dentro de las reglas de la Caja, **para cualquier empresa**: cualquier giro y zona del catálogo SUNAT, no un caso fijo.

**Reglas del motor** (de la propuesta y el README):
- `domain/` **no importa FastAPI, Pydantic ni la base de datos**: solo NumPy, SciPy y `tipos.py`. Todo se prueba con pytest y se puede usar desde un notebook.
- La simulación usa **semilla fija** (`np.random.default_rng(p.seed)`): mismos números en cada corrida de la demo.
- El LLM **no** decide la cuota: el motor recibe un `PerfilCliente` ya armado.

---

## Bloque 0 · Esqueleto

- [ ] **`domain/tipos.py`, junto con Jeffry** (contrato, sección 2 del README).
- [ ] **`backend/tests/conftest.py`**: fixture con un **`ContextoDatos` sintético** con giros de **temporadas distintas** (por ejemplo, uno agrícola, uno manufacturero, uno de comercio de campaña y uno de turismo de playa) y zonas de **exposición alta y baja**, más `Parametros` por defecto. Así los tests cubren perfiles variados desde el inicio. Es tu base para trabajar sin esperar los datos reales.
- [ ] **`domain/metricas.py`**:
  - cuota fija (método francés) desde monto, TEA y plazo;
  - VP para la Caja de cualquier cronograma (descontando a la TEA);
  - costo total para el cliente.
  - *Terminado cuando:* hay tests con un caso calculado a mano (por ejemplo, S/ 15 000, TEA 35 %, 12 meses).

## Bloque 1 · Funcionalidad crítica

- [ ] **`domain/escenarios.py` → `probabilidades_escenarios(estado, ctx)`**: `prob_base` × `ajuste_enfen[estado]`, normalizado para que sume 1.
  - *Tests:* suma 1, y pasar de `no_activo` a `alerta` sube las probabilidades de Niño.
- [ ] **`domain/temporada.py` + `domain/flujo.py`**: ingreso esperado mes a mes = ingreso típico × estacionalidad del giro, ajustado con los meses fuertes y flojos del perfil (promedio ponderado entre el giro y el cliente). Golpe por escenario = `golpe[escenario][giro]`, escalado por `exposicion_zona`.
- [ ] **`domain/simulacion.py`**: Monte Carlo vectorizado → arreglo `(escenario, trayectoria, mes)` de **excedente = ingreso − gastos fijos**. Unas 1000 trayectorias, sin bucles de Python por trayectoria.
  - *Tests:* misma semilla, mismo resultado; la media converge al flujo esperado.
- [ ] **`domain/optimizador.py`**: `scipy.optimize.linprog(method="highs")` con las restricciones de [STACK.md §6.2](../../STACK.md):
  - `VP ≥ VP fijo`;
  - `c_t ≤ cuantil_ε(excedente_t)`;
  - `c_t ≤ α·E[excedente_t]`;
  - `c_t ≥ c_min`;
  - `Σc ≤ (1+tope)·Σ fija`.

  El objetivo es **maximizar la holgura mínima**. Si no hay solución, relajar ε por pasos y devolver el aviso.
  - *Tests obligatorios:* **siempre `VP ≥ VP fijo` y `c_t ≥ c_min`**, y un caso sin solución que se relaja.
- [ ] **P(atraso) por escenario**: con las trayectorias, el porcentaje en que alguna cuota supera el excedente del mes. También la versión ponderada por las probabilidades de los escenarios.
- [ ] **`generar_cronogramas(sol, estado, ctx, p)`**: arma el `Resultado` con **fijo** y **flexible** (el de plan B puede ir igual al flexible hasta el bloque 2).
  - *Terminado cuando:* corre en **menos de 5 s** con 1000 trayectorias y 36 meses, medido en un test.

**✅ Integración 1 (con Jeffry):** `POST /cronogramas` real de punta a punta. Cambiar el ENFEN cambia probabilidades y cronogramas.

## Bloque 2 · Demo completa

- [ ] **`domain/plan_b.py`**: cronograma **flexible + plan B**.
  - Disparador: alerta del ENFEN **o** emergencia en la zona.
  - Durante los meses activos, cuota = `c_min`; la diferencia se recupera en los **meses fuertes del giro**, manteniendo `VP ≥ VP fijo`.
  - Nunca aumenta el monto prestado.
  - *Tests:* sin disparador no se activa; con disparador cumple VP y `c_min`.
- [ ] **`domain/cartera.py`** 🔁: backtest de la cartera sintética con fijo / flexible / flexible + plan B → % en atraso en el escenario Niño y VP para la Caja de cada uno. Debe correr la cartera completa en un tiempo razonable para la demo (vectorizar por cliente si hace falta).
- [ ] **Validar el motor en todos los giros × zonas** del catálogo SUNAT, con los datos reales de Jeffry (test parametrizado):
  - **siempre** (si falla, es un error): `VP ≥ VP fijo`, `c_t ≥ c_min`, 3 cronogramas, menos de 5 s;
  - **se espera** (si no se cumple, se revisa y se explica): el flexible baja la P(atraso) en el escenario Niño frente al fijo, y el plan B la baja todavía más.
  - Salida: un reporte de qué combinaciones no mejoran y por qué (por ejemplo, giros sin temporada marcada).
- [ ] **Casos de demo**: elegir 3 o 4 empresas de **giros y zonas distintos** (temporada agrícola, comercio de campaña, turismo, una zona muy expuesta y otra poco expuesta) que muestren bien la diferencia entre cronogramas. Dejarlos como tests de regresión con los números esperados.
- [ ] **Revisar los supuestos** (`EPSILON_ATRASO`, `ALFA_EXCEDENTE`, `TOPE_COSTO_TOTAL`) y anotar cuáles se pueden explicar en la demo y cuáles faltan definir con la Caja.

**✅ Integración 2 (con Jeffry y el equipo de React):** ensayo completo de los 4 puntos de la demo.

## Bloque 3 · Si sobra tiempo

- [ ] Modelo jerárquico bayesiano (PyMC) por giro × zona, **ajustado fuera de línea** con un script. Los parámetros se guardan en `data/processed/` y `flujo.py` solo los lee. Nunca se muestrea durante una petición.
- [ ] Calibrar el golpe de cada escenario con años análogos (1998, 2017, 2023) en las series del BCRP y la lluvia de PISCO.
- [ ] Contagio por rubro proveedor en el escenario de cada cliente.

---

## Lo que necesitas de Jeffry
| Qué | Cuándo | Mientras tanto |
| --- | --- | --- |
| `tipos.py` acordado | Bloque 0 | — (se hace juntos) |
| Clave de dotenvx para tu `.env` ([entorno.md](../entorno.md)) | Bloque 0 | El motor no la necesita: corre con la fixture |
| `ContextoDatos` real (estacionalidad, `prob_base`, `ajuste_enfen`, exposición) | Bloque 1 | Fixture sintética de `conftest.py` |
| Cartera sintética cargada | Bloque 2 | Cartera generada en el test |

## Lo que Jeffry necesita de ti
| Qué | Cuándo |
| --- | --- |
| `generar_cronogramas` y `probabilidades_escenarios` funcionando con la fixture | Bloque 1 |
| Backtest de cartera (`domain/cartera.py`) | Bloque 2 |
