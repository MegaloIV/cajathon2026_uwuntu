-- Tablas base del backend: catálogos, estado ENFEN con historial y evaluaciones.
--
-- Las escribe y lee la API (FastAPI con psycopg, conexión DATABASE_URL), nunca el
-- navegador directamente: por eso el rol `authenticated` solo puede leer catálogos y
-- estado ENFEN, y `anon` no tiene ningún permiso. Nombres en inglés y valores iguales
-- a los del contrato de la API (backend/CONVENCIONES.md §4).
--
-- Privacidad: ninguna tabla guarda nombres, DNI ni RUC. SUNAT entra solo agregado por
-- zona y rubro; la evaluación guarda la solicitud sin datos personales.

-- ---------------------------------------------------------------------------------
-- Catálogos (los carga el ETL desde el padrón SUNAT; copia en backend/data/fallback/)
-- ---------------------------------------------------------------------------------

create table if not exists public.zones (
  id               text primary key check (id ~ '^[a-z0-9_]+$'),   -- p. ej. el_porvenir
  name             text not null,
  province         text not null,
  region           text not null,
  ubigeo           char(6) unique,                                  -- código INEI del distrito
  lon              double precision check (lon between -180 and 180),
  lat              double precision check (lat between -90 and 90),
  exposure         double precision not null default 0 check (exposure between 0 and 1),
  exposure_method  text,                                            -- cenepred | default | …
  updated_at       timestamptz not null default now()
);

comment on table public.zones is
  'Distritos del catálogo. exposure: peligro de inundación o huaico (0 a 1), para diseñar el crédito, nunca para negarlo.';

create table if not exists public.business_types (
  id           text primary key check (id ~ '^[a-z0-9_]+$'),       -- p. ej. footwear
  name         text not null,                                        -- nombre visible, en español
  bcrp_sector  text not null,                                        -- sector BCRP de su estacionalidad
  updated_at   timestamptz not null default now()
);

comment on table public.business_types is
  'Giros detectados en el padrón SUNAT. Un giro sin serie propia usa la estacionalidad de su bcrp_sector.';

-- Empresas activas por zona y giro: solo el conteo, nunca el RUC ni la razón social.
create table if not exists public.zone_business_types (
  zone_id           text not null references public.zones (id) on delete cascade,
  business_type_id  text not null references public.business_types (id) on delete cascade,
  active_companies  integer not null check (active_companies >= 0),
  source            text not null default 'sunat_registry',
  updated_at        timestamptz not null default now(),
  primary key (zone_id, business_type_id)
);

comment on table public.zone_business_types is
  'Conteo agregado de empresas activas por zona y giro (padrón SUNAT). Sin datos de empresas individuales.';

-- ---------------------------------------------------------------------------------
-- Estado ENFEN: una fila por cambio; el vigente es el último.
-- ---------------------------------------------------------------------------------

create table if not exists public.enfen_status (
  id                  bigint generated always as identity primary key,
  status              text not null check (status in ('inactive', 'watch', 'alert')),
  expected_magnitude  text check (expected_magnitude in ('weak', 'moderate', 'strong', 'extraordinary')),
  source              text not null,                                 -- p. ej. "Comunicado oficial ENFEN N.° 20-2026"
  issued_on           date not null,                                 -- fecha del comunicado
  changed_in_demo     boolean not null default false,                -- true si lo forzó PUT /enfen/status en la demo
  changed_by          uuid references auth.users (id) on delete set null,
  created_at          timestamptz not null default now()
);

create index if not exists enfen_status_created_at_idx on public.enfen_status (created_at desc);

comment on table public.enfen_status is
  'Historial del estado ENFEN. El vigente es la fila más reciente (vista enfen_status_current).';

create or replace view public.enfen_status_current
with (security_invoker = true) as
  select id, status, expected_magnitude, source, issued_on, changed_in_demo, created_at
  from public.enfen_status
  order by created_at desc, id desc
  limit 1;

comment on view public.enfen_status_current is 'Estado ENFEN vigente: la última fila de enfen_status.';

-- ---------------------------------------------------------------------------------
-- Evaluaciones: lo que pidió el asesor y los 3 cronogramas que devolvió la API.
-- ---------------------------------------------------------------------------------

create table if not exists public.evaluations (
  id                uuid primary key default gen_random_uuid(),
  advisor_id        uuid references auth.users (id) on delete set null,
  business_type_id  text not null references public.business_types (id),
  zone_id           text not null references public.zones (id),
  enfen_status_id   bigint references public.enfen_status (id),      -- estado con el que se calculó
  request           jsonb not null,                                  -- cuerpo de POST /schedules
  response          jsonb not null,                                  -- respuesta de POST /schedules
  compute_time_ms   integer check (compute_time_ms >= 0),
  demo_data         boolean not null default false,                  -- calculada con datos de demostración
  created_at        timestamptz not null default now()
);

create index if not exists evaluations_advisor_created_idx on public.evaluations (advisor_id, created_at desc);
create index if not exists evaluations_zone_created_idx on public.evaluations (zone_id, created_at desc);

comment on table public.evaluations is
  'Historial de evaluaciones. request y response siguen el contrato de POST /schedules: sin nombres, DNI ni RUC.';

-- ---------------------------------------------------------------------------------
-- Seguridad: RLS en todas las tablas. La API escribe con service_role o como dueña.
-- El proyecto no da acceso automático al Data API: los grants van explícitos.
-- ---------------------------------------------------------------------------------

alter table public.zones                enable row level security;
alter table public.business_types       enable row level security;
alter table public.zone_business_types  enable row level security;
alter table public.enfen_status         enable row level security;
alter table public.evaluations          enable row level security;

-- Catálogos y ENFEN: cualquier usuario con sesión puede leerlos.
drop policy if exists "catalogo: leer" on public.zones;
create policy "catalogo: leer" on public.zones for select to authenticated using (true);

drop policy if exists "catalogo: leer" on public.business_types;
create policy "catalogo: leer" on public.business_types for select to authenticated using (true);

drop policy if exists "catalogo: leer" on public.zone_business_types;
create policy "catalogo: leer" on public.zone_business_types for select to authenticated using (true);

drop policy if exists "enfen: leer" on public.enfen_status;
create policy "enfen: leer" on public.enfen_status for select to authenticated using (true);

-- Evaluaciones: cada asesor ve solo las suyas. Escribirlas es cosa de la API.
drop policy if exists "evaluacion propia: leer" on public.evaluations;
create policy "evaluacion propia: leer" on public.evaluations for select to authenticated
  using ((select auth.uid()) = advisor_id);

grant select on public.zones, public.business_types, public.zone_business_types,
  public.enfen_status, public.enfen_status_current, public.evaluations to authenticated;

grant all on public.zones, public.business_types, public.zone_business_types,
  public.enfen_status, public.enfen_status_current, public.evaluations to service_role;
grant usage on all sequences in schema public to service_role;
