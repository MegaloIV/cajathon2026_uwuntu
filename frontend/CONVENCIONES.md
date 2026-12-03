# Convenciones del frontend

Reglas para escribir código en `frontend/`, para personas y agentes de IA. El frontend consume la API del backend; el contrato está en el README de la raíz (sección 4) y en `http://localhost:8000/docs` cuando la API está corriendo.

> **Estado:** solo está la estructura de carpetas. La base de Vite la genera el equipo de frontend (ver "Primera vez"). Las decisiones marcadas como **propuesta** se confirman con ese equipo.

## Stack (propuesta)

| | Herramienta |
| --- | --- |
| Base | **Vite + React + TypeScript** (las variables `VITE_` del `.env.example` ya suponen Vite) |
| Paquetes | **pnpm** (`pnpm-lock.yaml` versionado) |
| Lenguaje | TypeScript en modo `strict` |
| Lint | ESLint de la plantilla de Vite |
| Mapas | Leaflet: `GET /exposicion` devuelve GeoJSON estándar |
| Login | Supabase Auth (`VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`) |

## Primera vez

```bash
cd frontend
pnpm create vite@latest . --template react-ts   # en "directorio no vacío" elegir: ignorar archivos y continuar
pnpm install
pnpm dev                                        # http://localhost:5173
```

El backend acepta peticiones (CORS) solo desde `FRONTEND_ORIGIN`, que por defecto es `http://localhost:5173`.

## Estructura

```text
frontend/src/
├── api/              # ÚNICO lugar que llama al backend: cliente HTTP y tipos del OpenAPI
├── features/         # una carpeta por flujo de la app
│   ├── auth/         # login con Supabase Auth
│   ├── evaluacion/   # asesor: datos del cliente → 3 cronogramas + alerta temprana
│   ├── planificacion/# gerentes regionales: riesgo por zona × mes y metas sugeridas
│   ├── cartera/      # comparación fijo / estacional / plan B en la cartera
│   └── exposicion/   # mapa de zonas y rubros expuestos
├── components/ui/    # componentes genéricos (botón, tabla, tarjeta): sin lógica de negocio
├── hooks/            # hooks compartidos entre features
└── lib/              # utilidades: formato de moneda y fechas, cliente de Supabase (solo Auth)
```

- Cada `features/<flujo>/` tiene sus componentes, hooks y tipos propios. Lo que use más de un flujo sube a `components/`, `hooks/` o `lib/`.
- Una feature no importa archivos internos de otra feature.

## Datos y API

- **Toda llamada al backend pasa por `src/api/`.** Los componentes nunca usan `fetch` directo.
- **Tipos generados del OpenAPI** (propuesta: `openapi-typescript` contra `http://localhost:8000/openapi.json`). No se escriben a mano los tipos de la API; si el backend cambia, se regeneran.
- **Supabase solo para el login** (propuesta pendiente de confirmar en el equipo). Los datos del negocio siempre vienen de la API.
- URL de la API en `VITE_API_URL`.
- **Todo lo que empieza con `VITE_` se publica en el navegador:** nunca poner ahí claves secretas (`SUPABASE_SECRET_KEY`, `LLM_API_KEY`, `DATABASE_URL`).
- Mostrar siempre los estados de **carga, error y vacío**. Si la API devuelve un aviso (por ejemplo, que se relajó ε), se muestra al usuario.

## Para quién es cada pantalla

Según la entrevista con el mentor ([docs/entrevista-mentor.md](../docs/entrevista-mentor.md)):

| Usuario | Qué necesita | Pantalla |
| --- | --- | --- |
| Gerente de negocios y gerentes regionales | Planificar por zona y mes: riesgo, cartera expuesta, metas sugeridas | `planificacion/`, `exposicion/`, `cartera/` |
| Asesor de negocios | Algo **muy simple** para el día a día: semáforo de la zona, producto recomendado y el cronograma | `evaluacion/` (detalle de P(atraso) y VP plegado) |
| Cliente | No es prioridad | — |

## Estilo

- **Componentes** en `PascalCase.tsx`, uno por archivo, como funciones. **Hooks** en `useAlgo.ts`. Utilidades en `camelCase.ts`.
- **Nombres del dominio en español**, igual que en la API: `cronograma`, `cuota`, `planB`, `alertaTemprana`. El código técnico puede ir en inglés (`onClick`, `isLoading`).
- Props tipadas con `type`, sin `any`.
- **Formato peruano:** moneda con `Intl.NumberFormat("es-PE", { style: "currency", currency: "PEN" })` (S/ 1 480,20); fechas y meses en español. Las funciones de formato viven en `lib/`.
- Textos de la interfaz en español claro, sin jerga técnica (decir "probabilidad de atraso", no "P(atraso)").
- Accesibilidad básica: etiquetas en los formularios, contraste suficiente y no depender solo del color en los semáforos.

## Antes de cada commit

```bash
pnpm lint && pnpm build
```

## Git (se trabaja en `main`)

- Commits pequeños, en español y en imperativo: `agrega tabla de cuotas del cronograma estacional`.
- `git pull --rebase` antes de hacer push.
- No se suben `.env`, `node_modules/`, `dist/` ni configuración de herramientas de IA (`.claude/`, `CLAUDE.md`, `.cursor/`…).
