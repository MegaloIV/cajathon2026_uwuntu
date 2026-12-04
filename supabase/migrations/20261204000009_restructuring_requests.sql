-- Solicitudes de reprogramación o refinanciamiento de créditos que ya existen, con su
-- historial de estados.
--
-- Entrevista con el experto financiero (docs/entrevista-experto-financiero.md): el asesor
-- reprograma SOLO si el cliente lo solicita, hace una nueva evaluación (flujo de caja
-- completo), revisa en la central de riesgos que no esté sobreendeudado, le envía la
-- simulación y, si el cliente acepta, confirma y se emite el contrato nuevo. Regla 5 de
-- AGENTS.md: nada se reprograma sin el cliente.
--
-- Transiciones válidas (las valida la API y también la base, en el historial):
--   (alta) → requested → offered → accepted → confirmed
--                                ↘ rejected
--
-- Las escribe la API (FastAPI con psycopg, conexión directa con su propia verificación
-- del asesor); el navegador nunca escribe directo. Privacidad: sin nombres, DNI ni RUC.

-- ---------------------------------------------------------------------------------
-- Solicitudes
-- ---------------------------------------------------------------------------------

create table if not exists public.restructuring_requests (
  id                         uuid primary key default gen_random_uuid(),
  advisor_id                 uuid references auth.users (id) on delete set null,
  created_at                 timestamptz not null default now(),
  request                    jsonb not null,                  -- nueva evaluación, capacidad y opciones simuladas
  chosen_option              jsonb not null,                  -- opción elegida (reschedule o refinance)
  client_requested           boolean not null
    constraint restructuring_requests_client_requested_check check (client_requested),
  overindebtedness_checked   boolean not null default false,  -- central de riesgos revisada
  status                     text not null default 'requested'
    constraint restructuring_requests_status_check
    check (status in ('requested', 'offered', 'accepted', 'rejected', 'confirmed')),
  contract_number            text unique,                     -- se emite al confirmar
  contract                   jsonb,                           -- condiciones del contrato nuevo
  confirmed_at               timestamptz,
  constraint restructuring_requests_confirmed_check check (
    status <> 'confirmed'
    or (overindebtedness_checked and contract_number is not null and contract is not null
        and confirmed_at is not null)
  )
);

create index if not exists restructuring_requests_advisor_created_idx
  on public.restructuring_requests (advisor_id, created_at desc);
create index if not exists restructuring_requests_created_idx
  on public.restructuring_requests (created_at desc);

comment on table public.restructuring_requests is
  'Reprogramaciones y refinanciamientos solicitados por el cliente: nueva evaluación, opción elegida y contrato nuevo al confirmar. Sin nombres, DNI ni RUC.';
comment on column public.restructuring_requests.status is
  'requested | offered | accepted | rejected | confirmed. Se aplica solo si el cliente acepta y el asesor confirma tras revisar la central de riesgos.';

-- ---------------------------------------------------------------------------------
-- Historial: una fila por cambio de estado (quién, cuándo, de qué estado a cuál).
-- El alta queda como (null → requested).
-- ---------------------------------------------------------------------------------

create table if not exists public.restructuring_status_history (
  id           bigint generated always as identity primary key,
  request_id   uuid not null references public.restructuring_requests (id) on delete cascade,
  from_status  text,
  to_status    text not null,
  changed_by   uuid references auth.users (id) on delete set null,   -- asesor; null sin Supabase Auth
  note         text check (char_length(note) <= 500),
  created_at   timestamptz not null default now(),
  constraint restructuring_status_history_transition_check check (
    (from_status is null and to_status = 'requested')
    or (from_status is not null and (from_status, to_status) in (
      ('requested', 'offered'),
      ('offered', 'accepted'),
      ('offered', 'rejected'),
      ('accepted', 'confirmed')
    ))
  )
);

create index if not exists restructuring_status_history_request_idx
  on public.restructuring_status_history (request_id, created_at, id);

comment on table public.restructuring_status_history is
  'Historial de estados de cada solicitud de reprogramación. Solo transiciones válidas; sin nombres, DNI ni RUC en la nota.';

-- ---------------------------------------------------------------------------------
-- Seguridad: como evaluations. Cada asesor ve solo lo suyo; la API escribe con
-- service_role o como dueña.
-- ---------------------------------------------------------------------------------

alter table public.restructuring_requests        enable row level security;
alter table public.restructuring_status_history  enable row level security;

drop policy if exists "reprogramacion propia: leer" on public.restructuring_requests;
create policy "reprogramacion propia: leer" on public.restructuring_requests
  for select to authenticated
  using ((select auth.uid()) = advisor_id);

drop policy if exists "historial reprogramacion propia: leer" on public.restructuring_status_history;
create policy "historial reprogramacion propia: leer" on public.restructuring_status_history
  for select to authenticated
  using (
    exists (
      select 1
      from public.restructuring_requests r
      where r.id = restructuring_status_history.request_id
        and r.advisor_id = (select auth.uid())
    )
  );

grant select on public.restructuring_requests, public.restructuring_status_history to authenticated;
grant all on public.restructuring_requests, public.restructuring_status_history to service_role;
grant usage on all sequences in schema public to service_role;
