-- Autenticación de analistas (Supabase Auth).
-- auth.users ya existe y lo gestiona Supabase: aquí solo añadimos los datos
-- propios de la aplicación (nombre y rol) en una tabla espejo.

create table if not exists public.perfiles (
  id           uuid primary key references auth.users (id) on delete cascade,
  nombre       text,
  rol          text not null default 'analista'
               check (rol in ('analista', 'supervisor')),
  agencia      text,
  creado_en    timestamptz not null default now()
);

comment on table public.perfiles is
  'Datos de aplicación del analista. 1:1 con auth.users.';

-- RLS: cada quien ve y edita solo su propio perfil.
alter table public.perfiles enable row level security;

drop policy if exists "perfil propio: leer" on public.perfiles;
create policy "perfil propio: leer"
  on public.perfiles for select
  to authenticated
  using ((select auth.uid()) = id);

drop policy if exists "perfil propio: actualizar" on public.perfiles;
create policy "perfil propio: actualizar"
  on public.perfiles for update
  to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id and rol = (select p.rol from public.perfiles p where p.id = perfiles.id));

-- El proyecto se creó SIN "grant API access to new tables automatically",
-- así que la exposición al Data API va explícita.
grant select, update on public.perfiles to authenticated;
-- service_role (backend con la secret key) salta el RLS, pero igual necesita
-- el privilegio de tabla porque el grant automático está desactivado.
grant all on public.perfiles to service_role;

-- Al registrarse un usuario, se crea su perfil automáticamente.
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.perfiles (id, nombre)
  values (new.id, new.raw_user_meta_data ->> 'nombre');
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();
