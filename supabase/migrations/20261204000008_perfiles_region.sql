-- Región del gerente en perfiles: el gerente regional ve solo su región.
--
-- Motivo: según la entrevista con el mentor (docs/entrevista-mentor.md), el gerente de
-- negocios ve todas las zonas y cada gerente regional, solo las de su región. Con
-- `region` null el usuario ve todo (gerente de negocios); con un valor, la API limita a
-- esa región la planificación (GET /planning/zones), la cartera (POST /portfolio/simulation),
-- la exposición (GET /exposure) y el historial de evaluaciones (GET /evaluations).
--
-- Los valores son los de `zones.region` (p. ej. 'La Libertad'): un trigger rechaza una
-- región que no esté en el catálogo, para que un error de tipeo no deje al gerente sin datos.
-- Como el rol, la región la asigna el equipo (panel o SQL): nadie cambia la suya desde la app.

alter table public.perfiles
  add column if not exists region text;

comment on column public.perfiles.region is
  'null: ve todas las regiones (gerente de negocios). Con valor (uno de zones.region): '
  'gerente regional, la API le muestra solo esa región. La asigna el equipo, no el usuario.';

-- La región tiene que existir en el catálogo de zonas.
create or replace function public.check_perfil_region()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.region is not null
     and not exists (select 1 from public.zones z where z.region = new.region) then
    raise exception 'La región % no está en el catálogo de zonas (zones.region)', new.region
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

revoke all on function public.check_perfil_region() from public, anon, authenticated;

drop trigger if exists perfiles_region_valid on public.perfiles;
create trigger perfiles_region_valid
  before insert or update of region on public.perfiles
  for each row execute function public.check_perfil_region();

-- Nadie cambia su propio rol ni su región.
--
-- La política de 20261203000001_perfiles protegía el rol con una subconsulta a la misma
-- tabla (`rol = (select p.rol from public.perfiles p ...)`), pero Postgres la rechaza con
-- "infinite recursion detected in policy for relation perfiles": ningún usuario podía
-- actualizar nada de su perfil. Ahora la política solo exige que el perfil sea el propio y
-- las columnas que el usuario puede cambiar van por privilegio de columna: nombre y agencia.
-- rol, region, id y creado_en solo los cambia el equipo (service_role o el panel).
drop policy if exists "perfil propio: actualizar" on public.perfiles;
create policy "perfil propio: actualizar"
  on public.perfiles for update
  to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);

revoke update on public.perfiles from authenticated;
grant update (nombre, agencia) on public.perfiles to authenticated;

-- El resto de los grants no cambia (20261203000001_perfiles): select a authenticated y todo
-- a service_role; la columna nueva queda cubierta por ellos.
