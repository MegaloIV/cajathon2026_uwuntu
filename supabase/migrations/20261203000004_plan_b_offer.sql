-- Plan B ofrecido, aceptado, rechazado o confirmado en cada evaluación, con su historial.
--
-- Regla 5 de AGENTS.md: nada se reprograma sin el cliente. El disparador (ENFEN) solo
-- habilita el plan B; el asesor lo ofrece con la simulación, el cliente lo acepta o lo
-- rechaza y, si lo acepta, el asesor lo confirma después de revisar el sobreendeudamiento
-- en la central de riesgos. El motor no activa nada solo.
--
-- Transiciones válidas (las valida la API y también la base, en el historial):
--   not_offered → offered → accepted → confirmed
--                         ↘ rejected
--
-- Las escribe la API (FastAPI con psycopg); el navegador nunca escribe directo.

-- ---------------------------------------------------------------------------------
-- Estado vigente del plan B en cada evaluación
-- ---------------------------------------------------------------------------------

alter table public.evaluations
  add column if not exists plan_b_status text not null default 'not_offered'
    constraint evaluations_plan_b_status_check
    check (plan_b_status in ('not_offered', 'offered', 'accepted', 'rejected', 'confirmed'));

comment on column public.evaluations.plan_b_status is
  'Estado del plan B: not_offered | offered | accepted | rejected | confirmed. Se aplica solo si el cliente lo acepta y el asesor lo confirma.';

-- ---------------------------------------------------------------------------------
-- Historial: una fila por cambio de estado (quién, cuándo, de qué estado a cuál)
-- ---------------------------------------------------------------------------------

create table if not exists public.plan_b_status_history (
  id             bigint generated always as identity primary key,
  evaluation_id  uuid not null references public.evaluations (id) on delete cascade,
  from_status    text not null,
  to_status      text not null,
  changed_by     uuid references auth.users (id) on delete set null,   -- asesor; null sin Supabase Auth
  note           text check (char_length(note) <= 500),                -- p. ej. "cliente aceptó por WhatsApp"
  created_at     timestamptz not null default now(),
  constraint plan_b_status_history_transition_check check (
    (from_status, to_status) in (
      ('not_offered', 'offered'),
      ('offered', 'accepted'),
      ('offered', 'rejected'),
      ('accepted', 'confirmed')
    )
  )
);

create index if not exists plan_b_status_history_evaluation_idx
  on public.plan_b_status_history (evaluation_id, created_at, id);

comment on table public.plan_b_status_history is
  'Historial de cambios del plan B de cada evaluación. Solo transiciones válidas; sin nombres, DNI ni RUC en la nota.';

-- ---------------------------------------------------------------------------------
-- Seguridad: como en 20261203000003_create_base. Cada asesor ve solo lo suyo; la API
-- escribe con service_role o como dueña.
-- ---------------------------------------------------------------------------------

alter table public.plan_b_status_history enable row level security;

drop policy if exists "historial plan b propio: leer" on public.plan_b_status_history;
create policy "historial plan b propio: leer" on public.plan_b_status_history
  for select to authenticated
  using (
    exists (
      select 1
      from public.evaluations e
      where e.id = plan_b_status_history.evaluation_id
        and e.advisor_id = (select auth.uid())
    )
  );

grant select on public.plan_b_status_history to authenticated;
grant all on public.plan_b_status_history to service_role;
grant usage on all sequences in schema public to service_role;
