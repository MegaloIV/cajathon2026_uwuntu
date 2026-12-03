-- Cartera de créditos vigentes para el backtest (POST /portfolio/simulation), la vista de
-- planificación (GET /planning/zones) y el mapa de exposición.
--
-- Mientras no lleguen los datos de la Caja, es una cartera sintética: la genera
-- backend/scripts/synthetic_portfolio.py sobre el catálogo real (zonas y giros del padrón
-- SUNAT) y la carga backend/scripts/load_portfolio.py (is_synthetic = true). La API la lee
-- al arrancar; si no responde, usa la copia de backend/data/.
--
-- El perfil del cliente va en columnas, igual que ClientProfile de domain/contract.py,
-- para que la base valide los meses y los montos.
--
-- Privacidad: sin nombres, DNI ni RUC. Del RUC solo se guarda si el cliente lo tiene
-- (has_ruc); no se exige RUC al cliente (regla 7 de AGENTS.md).

create table if not exists public.portfolio_loans (
  id                      uuid primary key default gen_random_uuid(),
  business_type_id        text not null references public.business_types (id),
  zone_id                 text not null references public.zones (id),
  amount                  numeric(12, 2) not null check (amount > 0),          -- soles
  term_months             integer not null check (term_months > 0 and term_months <= 120),
  annual_rate             double precision not null check (annual_rate between 0 and 1),  -- TEA, 0.35 = 35 %
  start_month             date not null check (extract(day from start_month) = 1),       -- primer día del mes
  -- Perfil del cliente (ClientProfile): meses del año 1..12
  strong_months           smallint[] not null default '{}'
    check (strong_months <@ '{1,2,3,4,5,6,7,8,9,10,11,12}'::smallint[]),
  weak_months             smallint[] not null default '{}'
    check (weak_months <@ '{1,2,3,4,5,6,7,8,9,10,11,12}'::smallint[]),
  no_income_months        smallint[] not null default '{}'
    check (no_income_months <@ '{1,2,3,4,5,6,7,8,9,10,11,12}'::smallint[]),
  typical_monthly_income  numeric(12, 2) not null check (typical_monthly_income >= 0),
  fixed_expenses          numeric(12, 2) not null check (fixed_expenses >= 0),
  other_household_income  numeric(12, 2) not null default 0 check (other_household_income >= 0),
  other_debt_payments     numeric(12, 2) not null default 0 check (other_debt_payments >= 0),
  has_ruc                 boolean not null,                                    -- false = negocio informal
  is_synthetic            boolean not null default true,
  source                  text not null,                                       -- p. ej. synthetic_portfolio
  created_at              timestamptz not null default now()
);

create index if not exists portfolio_loans_zone_idx on public.portfolio_loans (zone_id);
create index if not exists portfolio_loans_business_type_idx on public.portfolio_loans (business_type_id);
create index if not exists portfolio_loans_source_idx on public.portfolio_loans (source);

comment on table public.portfolio_loans is
  'Cartera de créditos para el backtest y la planificación. Hoy sintética (is_synthetic): sin nombres, DNI ni RUC; solo has_ruc.';
comment on column public.portfolio_loans.has_ruc is
  'Si el negocio tiene RUC. Los clientes sin RUC (informales) también reciben crédito.';
comment on column public.portfolio_loans.source is
  'Quién cargó la fila: synthetic_portfolio (scripts/synthetic_portfolio.py) o la cartera de la Caja.';

-- ---------------------------------------------------------------------------------
-- Seguridad: como en 20261203000003_create_base. Con sesión se lee; solo la API escribe
-- (service_role o dueña). anon no tiene permisos.
-- ---------------------------------------------------------------------------------

alter table public.portfolio_loans enable row level security;

drop policy if exists "cartera: leer" on public.portfolio_loans;
create policy "cartera: leer" on public.portfolio_loans for select to authenticated using (true);

grant select on public.portfolio_loans to authenticated;
grant all on public.portfolio_loans to service_role;
